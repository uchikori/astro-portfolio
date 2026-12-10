"""Create/recheck local-only staged cutover drafts. Never deploy or modify DNS.

The disabled config remains the canonical current configuration. Drafts are
ignored and deliberately separate. They may not be deployed before approval.
"""
import argparse
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("prepare",ROOT/"scripts/prepare-production-config.py")
prepare=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


def drafts(disabled):
    stage=copy.deepcopy(disabled)
    # Config is one directory deeper than the actual disabled config.
    stage["main"]="../production.mjs"
    stage["assets"]["directory"]="../../dist-production"
    stage["d1_databases"][0]["migrations_dir"]="../migrations"
    stage["vars"]["CONTACT_ENABLED"]="1"
    live=copy.deepcopy(stage)
    live["vars"]["CONTACT_MONITOR_ENABLED"]="1"
    live["routes"]=[{"pattern":"www.uchiwa-design.net","custom_domain":True}]
    live["triggers"]={"crons":["*/15 * * * *"]}
    # No apex, wildcard, test recipient, public preview, or embedded secret.
    return {"production-contact-ready.jsonc":stage,"production-live-draft.jsonc":live}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run",action="store_true",help="Bundle both drafts locally, no network deployment")
    args=p.parse_args()
    prepare.require_ignored()
    disabled=prepare.expected_config()
    if prepare.guard.load_json(prepare.OUTPUT)!=disabled:
        raise RuntimeError("Current disabled production config differs")
    prepare.guard.check_artifacts(prepare.guard.DIST,prepare.guard.MANIFEST)
    folder=ROOT/"worker/.wrangler"
    folder.mkdir(exist_ok=True)
    for name,config in drafts(disabled).items():
        path=folder/name
        if subprocess.run(["git","check-ignore","-q",str(path.relative_to(ROOT))],cwd=ROOT).returncode!=0:
            raise RuntimeError("Draft must be ignored")
        if path.is_symlink():
            raise RuntimeError("Linked draft")
        if path.exists():
            if prepare.guard.load_json(path)!=config:
                raise RuntimeError("Existing draft differs; review, do not overwrite")
        else:
            with path.open("x",encoding="utf-8") as f:
                json.dump(config,f,indent=2)
        if args.dry_run:
            env=dict(os.environ,WRANGLER_SEND_METRICS="false")
            for key in tuple(env):
                if key.upper().startswith(("CLOUDFLARE_","CF_API_","WRANGLER_API_")):
                    env.pop(key)
            with tempfile.TemporaryDirectory(prefix="cutover-dryrun-") as out:
                r=subprocess.run([shutil.which("volta"),"run","--node","22.22.2","node",
                    str(ROOT.parent/"wrangler-tooling/node_modules/wrangler/bin/wrangler.js"),
                    "deploy","--config",str(path),"--dry-run","--outdir",out],
                    cwd=ROOT,env=env,capture_output=True,timeout=120)
                if r.returncode:
                    raise RuntimeError(name+" local dry-run failed")
        print(name+": "+("dry-run PASS" if args.dry_run else "prepared")+"; NOT DEPLOYED",flush=True)
    print("Current disabled config unchanged; no domain or trigger changes")


if __name__=="__main__":
    main()
