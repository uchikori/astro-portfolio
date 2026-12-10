"""Candidate-only publication. Default is validation + Wrangler dry-run; --deploy is explicit."""
import argparse
import base64
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OPS = ROOT.parent / "local-cms-ops"
CONFIG = ROOT / "worker/wrangler.candidate.jsonc"
VOLTA = shutil.which("volta")
WRANGLER = ["run", "--node", "22.22.2", "node", "../wrangler-tooling/node_modules/wrangler/bin/wrangler.js"]
ENV = dict(os.environ, WRANGLER_SEND_METRICS="false")

def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def guard():
    ops = load("contact-ops")
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    ops.config_check(config)
    base_keys = {"name","main","compatibility_date","workers_dev","preview_urls","assets","d1_databases","vars"}
    monitor_keys = {"send_email","triggers"}
    if set(config) not in (base_keys, base_keys | monitor_keys):
        raise RuntimeError("Unexpected candidate config keys")
    if config["workers_dev"] is not True or config["assets"] != {"directory":"../dist","binding":"ASSETS","not_found_handling":"404-page","run_worker_first":True}:
        raise RuntimeError("Unexpected candidate asset routing")
    vars_ = config["vars"]
    expected = {
        "CONTACT_ENABLED":"1", "CONTACT_DAILY_LIMIT":"2",
        "CONTACT_HOSTNAME":"uchiwa-contact-candidate.uchiwa-design.workers.dev",
        "CONTACT_FROM":"info@uchiwa-design.net", "CONTACT_TO":"info@uchiwa-design.net",
        "CONTACT_REPLY_TO":"info@uchiwa-design.net", "CONTACT_TEST_EMAIL":"uchiwa.cs@gmail.com"
    }
    if any(str(vars_.get(k)) != v for k,v in expected.items()) or not vars_.get("TURNSTILE_SITEKEY"):
        raise RuntimeError("Unexpected candidate contact settings")
    if set(config) == base_keys | monitor_keys:
        destination = json.loads((OPS/"verified-monitor-destination.json").read_text(encoding="utf-8-sig"))
        if destination.get("from") != "info@uchiwa-design.net" or not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",destination.get("to","")):
            raise RuntimeError("Verified monitor destination invalid")
        monitor = {"CONTACT_MONITOR_ENABLED":"1","CONTACT_MONITOR_FROM":destination["from"],"CONTACT_MONITOR_TO":destination["to"]}
        if any(vars_.get(k) != v for k,v in monitor.items()) or config["triggers"] != {"crons":["*/15 * * * *"]} or config["send_email"] != [{"name":"CONTACT_MONITOR_EMAIL","destination_address":destination["to"],"allowed_sender_addresses":[destination["from"]]}]:
            raise RuntimeError("Unexpected candidate monitor configuration")
    elif vars_.get("CONTACT_MONITOR_ENABLED") == "1":
        raise RuntimeError("Candidate monitor enabled without guarded binding")
    auth = json.loads((OPS/"candidate-auth.json").read_text(encoding="utf-8-sig"))
    authorization = "Basic " + base64.b64encode((auth["username"]+":"+auth["password"]).encode()).decode()
    if hashlib.sha256(authorization.encode()).hexdigest() != vars_.get("CANDIDATE_AUTH_HASH"):
        raise RuntimeError("Candidate authentication mismatch")
    if 'CONTACT_TEST_ONLY:"1"' not in (ROOT/"worker/candidate.mjs").read_text(encoding="utf-8"):
        raise RuntimeError("Missing candidate recipient guard")

def run(label, command, directory):
    log = directory / (label + ".log")
    print("Running " + label, flush=True)
    with log.open("wb") as out:
        result = subprocess.run(command, cwd=ROOT, env=ENV, stdout=out, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(label + " failed; review private log locally")
    print(label + " PASS", flush=True)
    return log

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deploy", action="store_true", help="Deploy only the protected candidate after all checks")
    parser.add_argument("--verify-existing", action="store_true", help="Skip rebuilding for dry-run verification only")
    args = parser.parse_args()
    if args.deploy and args.verify_existing:
        parser.error("Live deployment always requires a fresh build")
    if not VOLTA:
        raise RuntimeError("Volta missing")
    branch = subprocess.check_output(["git","branch","--show-current"], cwd=ROOT, text=True).strip()
    if branch != "migration/local-wordpress":
        raise RuntimeError("Run in the isolated migration worktree")
    if args.deploy and subprocess.check_output(["git","status","--porcelain"], cwd=ROOT, text=True).strip():
        raise RuntimeError("Commit reviewed migration changes before deploying")
    guard()
    checks = load("check-candidate-release")
    before = checks.public_ids()
    directory = OPS / ("publish-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    directory.mkdir(parents=True, exist_ok=False)
    py = sys.executable
    node = [VOLTA,"run","--node","22.22.2"]
    wr = [VOLTA,*WRANGLER]
    if not args.verify_existing:
        run("build",[*node,"npm","run","build:local"],directory)
    after = checks.public_ids()
    if before != after:
        raise RuntimeError("Published ID set changed during build; rebuild")
    report = checks.inspect(after, require_redirect=True)
    (directory/"release.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report), flush=True)
    run("static-audit",[py,"-B","scripts/audit-static-cms.py","dist","--report",str(directory/"audit.json")],directory)
    run("prepare-tests",[py,"-B","scripts/test-prepare-static-cms.py"],directory)
    run("download-tests",[*node,"npm","run","test:downloads"],directory)
    run("contact-tests",[*node,"npm","run","test:contact"],directory)
    run("contact-ui-tests",[*node,"node","scripts/test-contact-ui.mjs"],directory)
    run("preview-tests",[*node,"npm","run","test:local-preview"],directory)
    run("routing-tests",[*node,"npm","run","test:site-routing"],directory)
    run("ranking-tests",[*node,"npm","run","test:analytics-ranking"],directory)
    run("monitor-tests",[*node,"npm","run","test:contact-monitor"],directory)
    run("monitor-runtime-tests",[*node,"node","scripts/test-contact-monitor-runtime.mjs"],directory)
    run("resolution-tests",[py,"-B","scripts/test-contact-resolution.py"],directory)
    run("production-config-tests",[py,"-B","scripts/test-prepare-production-config.py"],directory)
    run("ops-tests",[py,"-B","scripts/test-contact-ops.py"],directory)
    guard()
    run("dry-run",[*wr,"deploy","--config","worker/wrangler.candidate.jsonc","--dry-run","--outdir",str(directory/"bundle")],directory)
    if args.deploy:
        # Store the previous deployment and confirm both secrets without fetching values.
        prev = run("previous-deployments",[*wr,"deployments","list","--config","worker/wrangler.candidate.jsonc","--json"],directory)
        secrets = run("secret-list",[*wr,"secret","list","--config","worker/wrangler.candidate.jsonc"],directory)
        names = {s["name"] for s in json.loads(secrets.read_text(encoding="utf-8-sig"))}
        if not {"TURNSTILE_SECRET","SMTP2GO_API_KEY"} <= names:
            raise RuntimeError("Candidate secrets missing")
        deploy = run("deploy",[*wr,"deploy","--config","worker/wrangler.candidate.jsonc"],directory)
        match = re.search(r"Current Version ID:\s*([a-f0-9-]{36})",deploy.read_text(encoding="utf-8",errors="replace"))
        if not match:
            raise RuntimeError("Deploy may have occurred; inspect deployment log before retrying")
        (directory/"version.txt").write_text(match.group(1),encoding="utf-8")
        print("Candidate version " + match.group(1), flush=True)
        run("live-smoke",[py,"-B","scripts/candidate-smoke.py"],directory)
        run("feature-qa",[*node,"node","scripts/candidate-feature-qa.mjs"],directory)
    print("Candidate " + ("deployed and verified" if args.deploy else "dry-run verified; no remote deployment"),flush=True)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Stopped: " + (str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__),file=sys.stderr)
        raise SystemExit(1)
