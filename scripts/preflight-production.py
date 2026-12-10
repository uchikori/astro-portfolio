"""Production preflight only. No deployment, route changes, secrets or email sends."""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OPS = ROOT.parent / "local-cms-ops"
DIST = ROOT / "dist-production"
MANIFEST = ROOT / ".astro/cms-downloads-production.json"

def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

def digest_tree(root):
    """Fingerprint paths, sizes and content, excluding nothing from the asset tree."""
    if not root.is_dir() or root.is_symlink():
        raise RuntimeError("Missing or linked production dist")
    digest = hashlib.sha256()
    count = size = 0
    for file in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        if file.is_symlink() or not file.resolve().is_relative_to(root.resolve()):
            raise RuntimeError("Linked or out-of-root asset")
        if not file.is_file():
            continue
        h = hashlib.sha256()
        with file.open("rb") as f:
            for chunk in iter(lambda: f.read(1024*1024), b""):
                h.update(chunk)
        n = file.stat().st_size
        digest.update(json.dumps([file.relative_to(root).as_posix(), n, h.hexdigest()], ensure_ascii=True).encode()+b"\n")
        count += 1
        size += n
    if not count:
        raise RuntimeError("Empty production dist")
    return {"sha256":digest.hexdigest(), "files":count, "bytes":size}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh",action="store_true",help="Rebuild from Local before verification")
    parser.add_argument("--live",action="store_true",help="Validate approved live configuration without deployment")
    args=parser.parse_args()
    if git("branch","--show-current")!="migration/local-wordpress":
        raise RuntimeError("Only the migration worktree is permitted")
    if git("status","--porcelain"):
        raise RuntimeError("Review and commit changes before running")
    commit=git("rev-parse","HEAD")
    volta=shutil.which("volta")
    if not volta:
        raise RuntimeError("Pinned Volta tooling unavailable")
    checks=load("check-candidate-release")
    setup=load("prepare-production-config")
    setup.require_ignored()
    cfg=setup.expected_config()
    if args.live:
        cfg=setup.live_config(cfg)
    if setup.guard.load_json(setup.OUTPUT)!=cfg:
        raise RuntimeError("Production configuration does not match selected mode; use --live after approved cutover")
    before=checks.public_ids()
    folder=OPS / ("production-preflight-"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    folder.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,WRANGLER_SEND_METRICS="false")
    def run(label,cmd):
        print("Running "+label,flush=True)
        with (folder/(label+".log")).open("wb") as out:
            r=subprocess.run(cmd,cwd=ROOT,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=1800)
        if r.returncode:
            raise RuntimeError(label+" failed; inspect private log")
        print(label+" PASS",flush=True)
    py=[sys.executable,"-B"]
    node=[volta,"run","--node","22.22.2"]
    if args.fresh:
        run("build",[*node,"npm","run","build:production-local"])
    after=checks.public_ids()
    if before!=after:
        raise RuntimeError("Public article IDs changed during preflight")
    result=checks.inspect(after,DIST,production=True,require_redirect=True)
    policy=(DIST / "contact/index.html").read_text(encoding="utf-8")
    for phrase in ("対応完了後1年間", "CloudflareおよびSMTP2GO", "info@uchiwa-design.net"):
        if phrase not in policy:
            raise RuntimeError("Compiled contact privacy policy missing required text")
    if "info@uchiwa-deisgn.net" in policy:
        raise RuntimeError("Compiled contact privacy policy contains old email typo")
    result["privacy_policy"]="PASS"
    run("static-audit",[*py,"scripts/audit-static-cms.py","dist-production","--manifest",".astro/cms-downloads-production.json","--report",str(folder/"audit.json")])
    run("downloads",[*node,"node","scripts/test-cms-downloads.mjs","--production"])
    for name in ("contact","local-preview","site-routing","analytics-ranking","contact-monitor"):
        run(name,[*node,"npm","run","test:"+name])
    run("contact-ui",[*node,"node","scripts/test-contact-ui.mjs","--production"])
    run("monitor-runtime",[*node,"node","scripts/test-contact-monitor-runtime.mjs"])
    for name in ("production-config","prepare-production-config","contact-resolution"):
        run(name,[*py,"scripts/test-"+name+".py"])
    run("live-production-dry-run" if args.live else "disabled-production-dry-run",[*py,"scripts/prepare-production-config.py","--dry-run",*(["--live"] if args.live else [])])
    if git("rev-parse","HEAD")!=commit or git("status","--porcelain"):
        raise RuntimeError("Source changed during preflight")
    if setup.guard.load_json(setup.OUTPUT)!=cfg:
        raise RuntimeError("Production config changed during preflight")
    if checks.public_ids()!=after:
        raise RuntimeError("Public article IDs changed during verification")
    result.update({"source_commit":commit,"fresh_build":args.fresh,
        "artifacts":digest_tree(DIST),"manifest_sha256":hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
        "contact":"enabled" if args.live else "disabled","monitor":"enabled" if args.live else "disabled","remote_deployment":False,
        "ready_to_switch":False,
        "remaining_gates":(["verify active production bindings and www route","explicit release approval","post-release smoke checks"] if args.live else ["verify current private production deployment","PC power-off independent device check","fresh DNS rollback evidence","explicit domain cutover approval","post-cutover production delivery and cron checks"])})
    (folder/"preflight.json").write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=True),flush=True)
    print("Preflight PASS; not permission to publish",flush=True)
if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print("Preflight stopped: "+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__),file=sys.stderr)
        sys.exit(1)
