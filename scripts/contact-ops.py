"""Read-only contact receipt operations. No public endpoint, no mail sends."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "worker/wrangler.candidate.jsonc"
WRANGLER = ROOT.parent / "wrangler-tooling/node_modules/wrangler/bin/wrangler.js"
FIELDS = "id, created_at, admin_state, reply_state"
ISSUE = "(admin_state <> 'submitted' OR reply_state <> 'submitted')"
QUERIES = {
    "summary": """SELECT COUNT(*) AS total,
        COUNT(CASE WHEN NOT (admin_state <> 'submitted' OR reply_state <> 'submitted') THEN 1 END) AS api_submitted,
        COUNT(CASE WHEN admin_state <> 'submitted' OR reply_state <> 'submitted' THEN 1 END) AS needs_review,
        COUNT(CASE WHEN admin_state='uncertain' OR reply_state='uncertain' THEN 1 END) AS uncertain,
        COUNT(CASE WHEN admin_state='failed' OR reply_state='failed' THEN 1 END) AS failed,
        COUNT(CASE WHEN admin_state='pending' OR reply_state='pending' OR admin_state='sending' OR reply_state='sending' THEN 1 END) AS pending_or_sending,
        COUNT(CASE WHEN (admin_state='submitted' AND COALESCE(admin_provider,'')='') OR (reply_state='submitted' AND COALESCE(reply_provider,'')='') THEN 1 END) AS missing_provider_id
        FROM contact_receipts""",
    "issues": f"SELECT {FIELDS} FROM contact_receipts WHERE {ISSUE} ORDER BY created_at DESC, id LIMIT {{limit}} OFFSET {{offset}}",
    "history": f"SELECT {FIELDS} FROM contact_receipts ORDER BY created_at DESC, id LIMIT {{limit}} OFFSET {{offset}}",
    "detail": "SELECT id, created_at, admin_state, reply_state, admin_provider, reply_provider, payload FROM contact_receipts WHERE id='{id}'",
}

def config_check(config):
    if config.get("name") != "uchiwa-contact-candidate" or config.get("main") != "candidate.mjs":
        raise ValueError("Refusing a non-candidate worker config")
    if config.get("routes") or config.get("route") or config.get("preview_urls") is not False:
        raise ValueError("Unexpected candidate routing")
    bindings = [b for b in config.get("d1_databases", []) if b.get("binding") == "CONTACT_DB"]
    if len(bindings) != 1 or bindings[0].get("database_name") != "uchiwa-contact-candidate" or bindings[0].get("database_id") != "bad8458f-74ac-4700-a098-9a3595b4aa9b":
        raise ValueError("Refusing an unknown database")

def query(command, limit=30, offset=0, receipt_id=None):
    if not 1 <= limit <= 100 or not 0 <= offset <= 100000:
        raise ValueError("limit must be 1-100 and offset 0-100000")
    if command == "detail":
        receipt = uuid.UUID(receipt_id or "")
        if receipt.version != 4:
            raise ValueError("Receipt ID must be UUID v4")
        return QUERIES[command].format(id=str(receipt))
    return QUERIES[command].format(limit=int(limit), offset=int(offset))

def run_read(sql):
    config_check(json.loads(CONFIG.read_text(encoding="utf-8-sig")))
    volta = shutil.which("volta")
    if not volta or not WRANGLER.is_file():
        raise RuntimeError("Volta or isolated Wrangler missing")
    env = dict(os.environ, WRANGLER_SEND_METRICS="false")
    result = subprocess.run([volta, "run", "--node", "22.22.2", "node", "../wrangler-tooling/node_modules/wrangler/bin/wrangler.js", "d1", "execute",
                             "CONTACT_DB", "--remote", "--config", "worker/wrangler.candidate.jsonc", "--command", " ".join(sql.split()), "--json"],
                            cwd=ROOT, env=env, capture_output=True, encoding="utf-8", errors="strict", timeout=90)
    if result.returncode:
        raise RuntimeError("Wrangler read failed; inspect Cloudflare login and configuration locally")
    data = json.loads(result.stdout)
    if len(data) != 1 or not data[0].get("success") or data[0].get("meta", {}).get("changes", 0):
        raise RuntimeError("Unexpected D1 response")
    return data[0]["results"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=QUERIES)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--id")
    parser.add_argument("--show-private", action="store_true", help="Explicitly reveal a single receipt in your private local terminal")
    parser.add_argument("--check", action="store_true", help="summary only: exit 2 when review is needed")
    args = parser.parse_args()
    if args.command == "detail" and (not args.show_private or not args.id):
        parser.error("detail requires --id and --show-private; never use in shared logs")
    if args.check and args.command != "summary":
        parser.error("--check is for summary only")
    try:
        rows = run_read(query(args.command, args.limit, args.offset, args.id))
        if args.command == "detail":
            for row in rows:
                row["payload"] = json.loads(row["payload"])
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        if args.check and (rows[0]["needs_review"] or rows[0]["missing_provider_id"]):
            return 2
        return 0
    except Exception as exc:
        # Error messages from subprocess or JSON may include personal data. Never echo them.
        print("Contact operations failed (" + type(exc).__name__ + ").", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
