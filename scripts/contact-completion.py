"""Private operator CLI for production business completion; no mail or deletion."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import uuid

from ops_paths import ops_dir

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def target():
    setup = load("prepare-production-config")
    setup.require_ignored()
    config = setup.guard.load_json(setup.OUTPUT)
    if config != setup.live_config(setup.expected_config()):
        raise RuntimeError("本番設定が一致しません。")
    expected = json.loads((ops_dir(ROOT) / "production-db.json").read_text(encoding="utf-8"))
    load("contact-resolution").config_check("production", config, expected["uuid"])
    update = load("update-site")
    update.current(config)
    return update


def receipt_id(value):
    parsed = uuid.UUID(value)
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError("UUID v4 required")
    return str(parsed)


def sql_for(action, value=None):
    if action == "summary":
        return """SELECT COUNT(*) AS total,
            COUNT(c.receipt_id) AS completed,
            COUNT(*)-COUNT(c.receipt_id) AS open,
            (SELECT COUNT(*) FROM contact_retention_eligible) AS due,
            (SELECT MAX(day) FROM contact_retention_runs) AS last_run,
            (SELECT deleted_count FROM contact_retention_runs ORDER BY day DESC LIMIT 1) AS last_deleted
            FROM contact_receipts r LEFT JOIN contact_completion c ON c.receipt_id=r.id"""
    if action == "list":
        return """SELECT r.id, r.created_at, c.completed_at, r.admin_state, r.reply_state
            FROM contact_receipts r LEFT JOIN contact_completion c ON c.receipt_id=r.id
            ORDER BY r.created_at DESC,r.id LIMIT 100"""
    id_ = receipt_id(value)
    if action == "inspect":
        return f"""SELECT r.id,r.created_at,c.completed_at,r.admin_state,r.reply_state
            FROM contact_receipts r LEFT JOIN contact_completion c ON c.receipt_id=r.id WHERE r.id='{id_}'"""
    if action == "complete":
        # Server time, no backdating; repeated completion does not restart the clock.
        return f"""INSERT INTO contact_completion(receipt_id)
            SELECT id FROM contact_receipts WHERE id='{id_}' ON CONFLICT(receipt_id) DO NOTHING"""
    if action == "reopen":
        return f"DELETE FROM contact_completion WHERE receipt_id='{id_}'"
    raise ValueError("Unknown command")


def execute(update, sql):
    rows = update.wrangler("d1", "execute", "CONTACT_DB", "--remote", "--command",
                           " ".join(sql.split()), "--json", json_output=True)
    if len(rows) != 1 or rows[0].get("success") is not True:
        raise RuntimeError("D1 の処理結果を確認できません。")
    return rows[0]["results"]


def main():
    parser = argparse.ArgumentParser(description="問い合わせの対応完了・再開を管理します。")
    parser.add_argument("action", choices=["summary", "list", "complete", "reopen", "manage"])
    parser.add_argument("--id")
    args = parser.parse_args()
    if args.action != "summary" and not sys.stdin.isatty():
        raise RuntimeError("非公開の対話式端末で操作してください。")
    update = target()
    if args.action == "manage":
        print("最新100件の受付（ID・日時・対応完了日時・配送状態）:")
        print(json.dumps(execute(update, sql_for("list")), ensure_ascii=False, indent=2))
        choice = input("1: 対応完了 / 2: 対応再開 / その他: 終了 > ").strip()
        if choice not in ("1", "2"):
            return
        args.action = "complete" if choice == "1" else "reopen"
        args.id = input("受付ID（管理者通知の X-Contact-Reference の UUID 部分）: ").strip()
    if args.action in ("complete", "reopen"):
        id_ = receipt_id(args.id)
    if args.action in ("summary", "list"):
        print(json.dumps(execute(update, sql_for(args.action)), ensure_ascii=False, indent=2))
        return
    rows = execute(update, sql_for("inspect", id_))
    if len(rows) != 1:
        raise RuntimeError("受付が見つかりません。")
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    label = "対応完了（1年の保存期間開始）" if args.action == "complete" else "対応再開（削除対象外）"
    if input(label + " にしますか？ " + args.action.upper() + " と入力: ").strip() != args.action.upper():
        print("中止しました。")
        return
    execute(update, sql_for(args.action, id_))
    result = execute(update, sql_for("inspect", id_))
    if len(result) != 1 or bool(result[0]["completed_at"]) != (args.action == "complete"):
        raise RuntimeError("変更後の状態を確認できません。")
    print(label + "：記録完了")


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print("操作中止: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)
