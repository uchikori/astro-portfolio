"""Validate the disabled-form production template; optional local Wrangler dry-run only.

The production template intentionally has no routes, D1, secrets or email addresses.
Adding a domain or activating contact requires separate approval and a new review.
The account's actual subscription and usage are not inferred from this config.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "worker/wrangler.production.example.jsonc"
DIST = ROOT / "dist-production"
MANIFEST = ROOT / ".astro/cms-downloads-production.json"
EXPECTED = {
    "name": "uchiwa-site-production",
    "main": "production.mjs",
    "compatibility_date": "2026-12-10",
    "workers_dev": False,
    "preview_urls": False,
    "assets": {
        "directory": "../dist-production",
        "binding": "ASSETS",
        "not_found_handling": "404-page",
        "run_worker_first": ["/api/*", "/preview", "/preview/*", "/cms-media/*.zip"],
    },
    "vars": {
        "CONTACT_ENABLED": "0",
        "CONTACT_HOSTNAME": "www.uchiwa-design.net",
        "CONTACT_DAILY_LIMIT": "10",
    },
}
# Published free-plan limits, checked 2026-12-10. The account's real usage is unknown.
# https://developers.cloudflare.com/workers/platform/limits/
# https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/
# https://developers.cloudflare.com/d1/platform/pricing/
# https://developers.cloudflare.com/d1/platform/limits/
# https://developers.cloudflare.com/turnstile/plans/
# https://support.smtp2go.com/hc/en-gb/articles/223087947-Free-Plan
FREE = {
    "worker_requests_per_day": 100000,
    "worker_cpu_ms_per_request": 10,
    "worker_subrequests_per_request": 50,
    "static_files_per_version": 20000,
    "static_file_bytes": 25 * 1024 * 1024,
    "d1_rows_read_per_day": 5000000,
    "d1_rows_written_per_day": 100000,
    "d1_storage_gb_per_account": 5,
    "turnstile_widgets_per_account": 20,
    "smtp2go_emails_per_month": 1000,
    "smtp2go_emails_per_day": 200,
}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RuntimeError("Duplicate JSON key")
        result[key] = value
    return result


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)


def validate_config(config):
    # Exact allowlist: prevents all cloud bindings, custom domains, candidate
    # routing/auth, inline secrets, paid features and activation of the form.
    if type(config) is not dict or config != EXPECTED:
        raise RuntimeError("Production template differs from disabled-form allowlist")
    if config["workers_dev"] is not False or config["preview_urls"] is not False:
        raise RuntimeError("Public development URLs must be disabled")
    return {"config": "PASS", "contact": "disabled", "cloud_bindings": 0,
            "custom_domains": 0, "free_plan_limits": FREE,
            "potential_form_emails_per_31_days": 2 * 31 * int(config["vars"]["CONTACT_DAILY_LIMIT"])}


def check_artifacts(dist, manifest_path):
    if not dist.is_dir() or not (dist / "index.html").is_file() or not (dist / "404.html").is_file():
        raise RuntimeError("Production dist is missing or incomplete")
    if b'name="uchiwa-environment" content="production"' not in (dist / "index.html").read_bytes():
        raise RuntimeError("Production build marker missing from home page")
    if not manifest_path.is_file():
        raise RuntimeError("Separate production ZIP manifest is missing")
    manifest = load_json(manifest_path)
    if not isinstance(manifest, dict):
        raise RuntimeError("Invalid production ZIP manifest")
    for url, entry in manifest.items():
        if not url.startswith("/cms-media/") or not url.endswith(".zip"):
            raise RuntimeError("ZIP manifest route is outside the Worker-first ZIP pattern")
        target = (dist / unquote(url).lstrip("/")).resolve()
        if not target.is_relative_to(dist.resolve()) or target.exists():
            raise RuntimeError("ZIP manifest route collides with a static file or escapes dist")
        if not isinstance(entry.get("parts"), list) or not entry["parts"]:
            raise RuntimeError("ZIP manifest has no parts")
        if len(entry["parts"]) > FREE["worker_subrequests_per_request"]:
            raise RuntimeError("ZIP exceeds conservative free Worker subrequest budget")
    redirect = dist / "_redirects"
    if not redirect.is_file():
        raise RuntimeError("Existing permanent legacy redirect is missing from production dist")
    rules = [line.split() for line in redirect.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if rules not in [[["/web-tips/1970/", "/web-tips/1582", "308"]],
                     [["/web-tips/1970/", "/web-tips/1582/", "308"]]]:
        raise RuntimeError("Production redirect rules differ from the existing permanent redirect")
    if not (dist / "web-tips/1582/index.html").is_file():
        raise RuntimeError("Legacy redirect destination missing")
    count = 0
    for path in dist.rglob("*"):
        if path.is_symlink() or not path.resolve().is_relative_to(dist.resolve()):
            raise RuntimeError("Linked or out-of-root production asset")
        if not path.is_file():
            continue
        count += 1
        if path.stat().st_size > FREE["static_file_bytes"]:
            raise RuntimeError("Production asset exceeds 25 MiB free-plan limit")
        if path.suffix.lower() == ".html":
            data = path.read_bytes()
            if b'name="uchiwa-environment" content="candidate"' in data:
                raise RuntimeError("Candidate build marker found in production assets")
            if path.name == "index.html" and b'name="uchiwa-environment" content="production"' not in data:
                raise RuntimeError("Production build marker missing from a public page")
        if path.relative_to(dist).parts[0] in {"preview", "api"}:
            raise RuntimeError("Static API/preview artifact in production dist")
    if count > FREE["static_files_per_version"]:
        raise RuntimeError("Production exceeds free-plan static file count")
    return {"artifacts": "PASS", "files": count, "split_zips": len(manifest)}


def dry_run():
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
    if branch != "migration/local-wordpress":
        raise RuntimeError("Run in isolated migration worktree")
    if not (ROOT / "worker/production.mjs").is_file():
        raise RuntimeError("Separate production Worker entry is missing")
    volta = shutil.which("volta")
    wrangler = ROOT.parent / "wrangler-tooling/node_modules/wrangler/bin/wrangler.js"
    if not volta or not wrangler.is_file():
        raise RuntimeError("Pinned local Volta/Wrangler tooling is missing")
    env = dict(os.environ, WRANGLER_SEND_METRICS="false")
    # A dry-run must not depend on credentials in the caller's environment.
    for key in tuple(env):
        if key.upper().startswith(("CLOUDFLARE_", "CF_API_", "WRANGLER_API_")):
            env.pop(key)
    with tempfile.TemporaryDirectory(prefix="uchiwa-production-dryrun-") as bundle:
        cmd = [volta, "run", "--node", "22.22.2", "node", str(wrangler),
               "deploy", "--config", str(CONFIG), "--dry-run", "--outdir", bundle]
        completed = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=120)
        if completed.returncode != 0:
            raise RuntimeError("Wrangler dry-run failed (exit %d); review locally without sharing secrets" % completed.returncode)
    return {"wrangler_dry_run": "PASS", "remote_deployment": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-existing", action="store_true", help="Also check separately built production assets")
    parser.add_argument("--dry-run", action="store_true", help="Check assets and bundle locally; never deploy")
    args = parser.parse_args()
    result = validate_config(load_json(CONFIG))
    if args.verify_existing or args.dry_run:
        result.update(check_artifacts(DIST, MANIFEST))
    if args.dry_run:
        result.update(dry_run())
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Stopped: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__), file=sys.stderr)
        raise SystemExit(1)
