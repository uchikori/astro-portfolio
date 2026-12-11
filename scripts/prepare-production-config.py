"""Prepare a local, disabled production Worker configuration. Never deploy.

Input files in ../local-cms-ops:
  production-db.json: {"name": "uchiwa-contact-production", "uuid": "..."}
  production-turnstile.json: {"sitekey": "..."} (public site key only)
  verified-monitor-destination.json: {"from": "...", "to": "..."}
No secret files are read. Candidate config supplies only the comparison identifiers.
Output is ignored by Git. Different existing configurations are never overwritten.
"""
import argparse
import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
OPS = ROOT.parent / "local-cms-ops"
OUTPUT = ROOT / "worker/wrangler.production.jsonc"
CANDIDATE = ROOT / "worker/wrangler.candidate.jsonc"
DB_NAME = "uchiwa-contact-production"
CONTACT_ADDRESS = "info@uchiwa-design.net"
ADDRESS = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}")
SITEKEY = re.compile(r"0x[0-9A-Za-z_-]{10,100}")

spec = importlib.util.spec_from_file_location("production_guard", ROOT / "scripts/check-production-config.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def metadata(path, keys):
    if not path.is_file():
        raise RuntimeError("Missing private metadata: " + path.name)
    try:
        obj = guard.load_json(path)
    except (ValueError, OSError, RuntimeError):
        raise RuntimeError("Invalid metadata JSON: " + path.name) from None
    if type(obj) is not dict or set(obj) != set(keys) or any(type(v) is not str for v in obj.values()):
        raise RuntimeError("Unexpected metadata keys or types: " + path.name)
    return obj


def canonical_uuid(value):
    try:
        parsed = uuid.UUID(value)
        if parsed.int and str(parsed) == value:
            return value
    except (ValueError, TypeError, AttributeError):
        pass
    raise RuntimeError("Invalid production database UUID")


def valid_address(value):
    return (isinstance(value, str) and len(value) <= 254 and
            ADDRESS.fullmatch(value) is not None and ".." not in value)


def candidate_identifiers(path):
    # Never print this file or copy candidate values into production. Only
    # compare its public database identifier and Turnstile site key.
    if not path.is_file():
        raise RuntimeError("Candidate config is required to check resource separation")
    try:
        cfg = guard.load_json(path)
        bindings = [db for db in cfg["d1_databases"] if db["binding"] == "CONTACT_DB"]
        if len(bindings) != 1:
            raise ValueError("binding count")
        db_id = canonical_uuid(bindings[0]["database_id"])
        sitekey = cfg["vars"]["TURNSTILE_SITEKEY"]
        if not isinstance(sitekey, str) or SITEKEY.fullmatch(sitekey) is None:
            raise ValueError("sitekey")
        return db_id, sitekey
    except (KeyError, TypeError, ValueError, RuntimeError, OSError):
        raise RuntimeError("Cannot verify candidate resource identifiers") from None


def prepare(template, db, turnstile, monitor, candidate):
    guard.validate_config(template)
    if db["name"] != DB_NAME:
        raise RuntimeError("Unexpected production database name")
    db_id = canonical_uuid(db["uuid"])
    sitekey = turnstile["sitekey"]
    if not isinstance(sitekey, str) or SITEKEY.fullmatch(sitekey) is None:
        raise RuntimeError("Invalid public Turnstile site key")
    # Cloudflare's published dummy keys contain this fixed test suffix.
    if sitekey.endswith("AA") and re.fullmatch(r"[123]x0+AA", sitekey):
        raise RuntimeError("Turnstile test key is prohibited")
    if db_id == candidate[0] or sitekey == candidate[1]:
        raise RuntimeError("Production resource matches a candidate resource")
    sender, recipient = monitor["from"], monitor["to"]
    if not valid_address(sender) or not valid_address(recipient):
        raise RuntimeError("Invalid verified monitor addresses")
    if sender.rsplit("@", 1)[1].lower() != "uchiwa-design.net":
        raise RuntimeError("Monitor sender must use the existing business domain")
    config = copy.deepcopy(template)
    config["d1_databases"] = [{
        "binding": "CONTACT_DB", "database_name": DB_NAME,
        "database_id": db_id, "migrations_dir": "migrations",
    }]
    config["vars"].update({
        "TURNSTILE_SITEKEY": sitekey,
        "CONTACT_FROM": CONTACT_ADDRESS,
        "CONTACT_TO": CONTACT_ADDRESS,
        "CONTACT_REPLY_TO": CONTACT_ADDRESS,
        "CONTACT_MONITOR_ENABLED": "0",
        "CONTACT_MONITOR_FROM": sender,
        "CONTACT_MONITOR_TO": recipient,
    })
    config["send_email"] = [{
        "name": "CONTACT_MONITOR_EMAIL",
        "destination_address": recipient,
        "allowed_sender_addresses": [sender],
    }]
    # No route, cron, test recipient, secret, or enabled state can enter
    # this object through metadata; only the explicitly listed fields.
    return config


def expected_config():
    return prepare(
        guard.load_json(guard.CONFIG),
        metadata(OPS / "production-db.json", {"name", "uuid"}),
        metadata(OPS / "production-turnstile.json", {"sitekey"}),
        metadata(OPS / "verified-monitor-destination.json", {"from", "to"}),
        candidate_identifiers(CANDIDATE),
    )


def live_config(disabled):
    """Exact approved www-only production configuration after cutover."""
    config = copy.deepcopy(disabled)
    config["vars"].update(CONTACT_ENABLED="1", CONTACT_MONITOR_ENABLED="1")
    config["routes"] = [{"pattern": "www.uchiwa-design.net", "custom_domain": True}]
    config["triggers"] = {"crons": ["*/15 * * * *"]}
    return config


def require_ignored():
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
    if branch != "migration/local-wordpress":
        raise RuntimeError("Run only in the isolated migration worktree")
    relative = "worker/wrangler.production.jsonc"
    ignored = subprocess.run(["git", "check-ignore", "-q", "--", relative], cwd=ROOT)
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "--", relative],
                             cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if ignored.returncode != 0 or tracked.returncode != 1:
        raise RuntimeError("Production config must be ignored and untracked")


def write_config(output, config):
    if output.is_symlink():
        raise RuntimeError("Refusing linked production config")
    if output.exists():
        if guard.load_json(output) != config:
            raise RuntimeError("Existing production config differs; review privately before replacing")
        return "unchanged"
    # Exclusive creation: never overwrite an existing or concurrently created file.
    with output.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(config, file, indent=2, ensure_ascii=True)
        file.write("\n")
    return "created"


def dry_run(config):
    if guard.load_json(OUTPUT) != config:
        raise RuntimeError("Production config changed before dry-run")
    guard.check_artifacts(guard.DIST, guard.MANIFEST)
    if not (ROOT / "worker/production.mjs").is_file():
        raise RuntimeError("Missing production Worker entry")
    volta = shutil.which("volta")
    wrangler = ROOT.parent / "wrangler-tooling/node_modules/wrangler/bin/wrangler.js"
    if not volta or not wrangler.is_file():
        raise RuntimeError("Pinned local Volta/Wrangler tooling is missing")
    env = dict(os.environ, WRANGLER_SEND_METRICS="false")
    for key in tuple(env):
        if key.upper().startswith(("CLOUDFLARE_", "CF_API_", "WRANGLER_API_")):
            env.pop(key)
    with tempfile.TemporaryDirectory(prefix="uchiwa-production-dryrun-") as bundle:
        cmd = [volta, "run", "--node", "22.22.2", "node", str(wrangler),
               "deploy", "--config", str(OUTPUT), "--dry-run", "--outdir", bundle]
        result = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError("Wrangler dry-run failed (exit %d)" % result.returncode)
    return "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Also bundle locally with existing production artifacts")
    parser.add_argument("--live", action="store_true", help="Validate approved live www-only configuration; never deploy")
    args = parser.parse_args()
    require_ignored()
    config = expected_config()
    if args.live:
        config = live_config(config)
    status = write_config(OUTPUT, config)
    report = {"config": status, "contact": "enabled" if args.live else "disabled", "monitor": "enabled" if args.live else "disabled",
              "cron": args.live, "routes": args.live, "remote_deployment": False}
    if args.dry_run:
        report["wrangler_dry_run"] = dry_run(config)
    print(json.dumps(report, ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Stopped: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__), file=sys.stderr)
        raise SystemExit(1)
