"""Read-only receipt resolution review and local, append-only SQL draft preparation.

No cloud writes, mail sends, deployment or deletion. A draft is not a resolution.
Only a separately authorized operator may apply a reviewed draft to its pinned D1.
Run on a private terminal; receipt UUIDs and drafts are sensitive operational metadata.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_ID = "bad8458f-74ac-4700-a098-9a3595b4aa9b"
TARGETS = {
    "candidate": ("uchiwa-contact-candidate", "candidate.mjs", "uchiwa-contact-candidate",
                  "uchiwa-contact-candidate.uchiwa-design.workers.dev"),
    "production": ("uchiwa-site-production", "production.mjs", "uchiwa-contact-production",
                   "www.uchiwa-design.net"),
}
OUTCOMES = {
    "delivered": ("provider_delivery", "recipient_confirmation"),
    "handled": ("manual_handled",),
    "reopen": ("correction",),
}
STATES = ("pending", "sending", "submitted", "failed", "uncertain")


def canonical_uuid(value, version=None):
    parsed = uuid.UUID(value or "")
    if str(parsed) != value or (version is not None and parsed.version != version):
        raise ValueError("Invalid canonical UUID")
    return str(parsed)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def config_check(target, config, expected_database_id=None):
    if target not in TARGETS:
        raise ValueError("Unknown environment")
    worker, main, db_name, hostname = TARGETS[target]
    if target == "candidate":
        if expected_database_id not in (None, CANDIDATE_ID):
            raise ValueError("Candidate database pin mismatch")
        expected_database_id = CANDIDATE_ID
    else:
        expected_database_id = canonical_uuid(expected_database_id)
        if expected_database_id == CANDIDATE_ID:
            raise ValueError("Production must not use candidate D1")
    if (config.get("name"), config.get("main")) != (worker, main):
        raise ValueError("Unexpected worker identity")
    if config.get("env") or config.get("preview_urls") is not False:
        raise ValueError("Unexpected environment override or preview setting")
    vars_ = config.get("vars", {})
    if vars_.get("CONTACT_HOSTNAME") != hostname:
        raise ValueError("Unexpected hostname")
    if target == "candidate":
        if config.get("route") or config.get("routes") or config.get("workers_dev") is not True:
            raise ValueError("Unexpected candidate routing")
    else:
        if config.get("workers_dev") is not False or any(
                key in vars_ for key in ("CONTACT_TEST_ONLY", "CONTACT_TEST_EMAIL", "CANDIDATE_AUTH_HASH")):
            raise ValueError("Unexpected production settings")
    bindings = config.get("d1_databases", [])
    if (len(bindings) != 1 or bindings[0].get("binding") != "CONTACT_DB"
            or bindings[0].get("database_name") != db_name
            or bindings[0].get("database_id") != expected_database_id
            or "preview_database_id" in bindings[0]):
        raise ValueError("D1 binding does not match reviewed target")
    return expected_database_id


def config_path(target):
    if target not in TARGETS:
        raise ValueError("Unknown environment")
    return ROOT / ("worker/wrangler." + target + ".jsonc")


def load_target(target, expected_database_id):
    path = config_path(target)
    config = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    return path, config_check(target, config, expected_database_id)


def missing(kind):
    return f"(trim(coalesce({kind}_provider,''),char(9)||char(10)||char(13)||' ')='')"


def eligible(kind):
    return f"""({kind}_state IN ('failed','uncertain')
       OR ({kind}_state='submitted' AND {missing(kind)})
       OR ({kind}_state IN ('pending','sending') AND julianday(created_at)<=julianday('now','-15 minutes')))"""


def effective(kind):
    return f"EXISTS(SELECT 1 FROM contact_resolution_effective e WHERE e.receipt_id=r.id AND e.kind='{kind}')"


def query(command, receipt_id=None):
    # All possible remote queries are fixed SELECT templates; no arbitrary SQL.
    if command == "summary":
        columns = ["COUNT(*) AS receipts"]
        for kind in ("admin", "reply"):
            columns += [
                f"COUNT(CASE WHEN {eligible(kind)} AND NOT {effective(kind)} THEN 1 END) AS {kind}_open",
                f"COUNT(CASE WHEN {eligible(kind)} AND {effective(kind)} THEN 1 END) AS {kind}_resolved",
            ]
        return "SELECT " + ",".join(columns) + " FROM contact_receipts r"
    if command == "inspect":
        receipt_id = canonical_uuid(receipt_id, 4)
        fields = ["created_at"]
        for kind in ("admin", "reply"):
            fields += [f"{kind}_state", f"{missing(kind)} AS {kind}_missing",
                       f"{eligible(kind)} AS {kind}_eligible", f"{effective(kind)} AS {kind}_resolved",
                       f"coalesce((SELECT MAX(seq) FROM contact_resolution_events e WHERE e.receipt_id=r.id AND e.kind='{kind}'),0) AS {kind}_seq"]
        return "SELECT " + ",".join(fields) + f" FROM contact_receipts r WHERE id='{receipt_id}'"
    raise ValueError("Unknown read command")


def run_read(target, expected_database_id, command, receipt_id=None):
    sql = query(command, receipt_id)
    path, db_id = load_target(target, expected_database_id)
    volta = shutil.which("volta")
    wrangler = ROOT.parent / "wrangler-tooling/node_modules/wrangler/bin/wrangler.js"
    if not volta or not wrangler.is_file():
        raise RuntimeError("Isolated Wrangler tooling missing")
    env = dict(os.environ, WRANGLER_SEND_METRICS="false")
    result = subprocess.run([volta, "run", "--node", "22.22.2", "node", str(wrangler),
                             "d1", "execute", "CONTACT_DB", "--remote", "--config",
                             str(path), "--command", " ".join(sql.split()), "--json"],
                            cwd=ROOT, env=env, capture_output=True, encoding="utf-8", timeout=90)
    if result.returncode:
        raise RuntimeError("D1 read failed")
    data = json.loads(result.stdout)
    if (not isinstance(data, list) or len(data) != 1 or data[0].get("success") is not True
            or data[0].get("meta", {}).get("changes") != 0
            or not isinstance(data[0].get("results"), list)):
        raise RuntimeError("Unexpected read response")
    return db_id, data[0]["results"]


def draft_sql(target, database_id, receipt_id, kind, outcome, evidence, row, event_id):
    if target not in TARGETS:
        raise ValueError("Unknown target")
    database_id = canonical_uuid(database_id)
    if (target == "candidate") != (database_id == CANDIDATE_ID):
        raise ValueError("Database pin mismatch")
    receipt_id = canonical_uuid(receipt_id, 4)
    event_id = canonical_uuid(event_id, 4)
    if kind not in ("admin", "reply") or outcome not in OUTCOMES or evidence not in OUTCOMES[outcome]:
        raise ValueError("Invalid resolution choice")
    state, absent, seq = row.get(kind + "_state"), row.get(kind + "_missing"), row.get(kind + "_seq")
    if state not in STATES or type(absent) is not int or absent not in (0, 1):
        raise ValueError("Invalid receipt snapshot")
    if type(seq) is not int or not 0 <= seq <= 9007199254740991:
        raise ValueError("Invalid resolution history snapshot")
    if row.get(kind + "_eligible") != 1 or row.get(kind + "_resolved") != int(outcome == "reopen"):
        raise ValueError("Receipt leg not eligible for this action")
    # No free text or provider/customer data. SQL trigger rechecks live eligibility.
    return (
        "-- PRIVATE DRAFT ONLY; not applied. Operator attestation, not an API delivery state.\n"
        f"-- target: {target}; expected D1 UUID: {database_id}\n"
        "-- Independently verify the selected D1 UUID before applying. Never apply to another database.\n"
        "-- Do not replay, auto-resend or attach this draft to shared logs.\n"
        "INSERT INTO contact_resolution_events "
        "(event_id,receipt_id,kind,outcome,observed_state,observed_missing,observed_seq,evidence)\n"
        f"VALUES ('{event_id}','{receipt_id}','{kind}','{outcome}','{state}',{absent},{seq},'{evidence}');\n"
    )


def write_draft(target, database_id, event_id, content):
    # Sibling of the worktree, within the original repository's ignored backups.
    # Windows ACLs are inherited: operator must restrict this directory to private access.
    if target not in TARGETS or (target == "candidate") != (database_id == CANDIDATE_ID):
        raise ValueError("Draft target mismatch")
    base = ROOT.parent / "local-cms-ops" / "contact-resolution-drafts"
    folder = base / target / canonical_uuid(database_id)
    if folder.resolve() != folder.absolute():
        raise RuntimeError("Draft directory contains a redirect or symlink")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if folder.resolve() != folder.absolute():
        raise RuntimeError("Draft directory contains a redirect or symlink")
    path = folder / (canonical_uuid(event_id, 4) + ".sql")
    # Exclusive creation: preserve previous drafts and do not replace an event.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
        out.write(content)
        out.flush()
        os.fsync(out.fileno())
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("summary", "inspect", "prepare"))
    parser.add_argument("--target", choices=TARGETS, required=True)
    parser.add_argument("--expected-database-id", help="Required for production; independently verified D1 UUID")
    parser.add_argument("--id", help="Receipt UUID v4, private terminal only")
    parser.add_argument("--kind", choices=("admin", "reply"))
    parser.add_argument("--outcome", choices=OUTCOMES)
    parser.add_argument("--evidence", choices=tuple(v for values in OUTCOMES.values() for v in values))
    parser.add_argument("--private-terminal", action="store_true")
    parser.add_argument("--confirm-reviewed", action="store_true", help="I verified this mail leg and evidence manually")
    args = parser.parse_args()
    if args.target == "production" and not args.expected_database_id:
        parser.error("Production requires an independently reviewed database UUID")
    if args.command != "summary" and (not args.private_terminal or not args.id):
        parser.error("Inspect/prepare requires --id and --private-terminal")
    if args.command == "prepare" and not all((args.kind, args.outcome, args.evidence, args.confirm_reviewed)):
        parser.error("Prepare requires kind, outcome, evidence and explicit review confirmation")
    try:
        db_id, rows = run_read(args.target, args.expected_database_id,
                               "summary" if args.command == "summary" else "inspect", args.id)
        if args.command == "prepare":
            if len(rows) != 1:
                raise ValueError("Receipt not found")
            event_id = str(uuid.uuid4())
            content = draft_sql(args.target, db_id, args.id, args.kind, args.outcome, args.evidence, rows[0], event_id)
            path = write_draft(args.target, db_id, event_id, content)
            print(json.dumps({"status": "draft_created_not_applied", "target": args.target,
                              "draft_filename": path.name}, ensure_ascii=True))
        else:
            print(json.dumps(rows, ensure_ascii=True, indent=2))
        return 0
    except Exception:
        # No subprocess output, personal data, receipt UUID or provider identifiers in errors.
        print("Contact resolution operation failed; verify target, migration and receipt state privately.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
