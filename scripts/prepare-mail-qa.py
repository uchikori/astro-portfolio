"""Generate an isolated, expiring, test-recipient-only Worker config. No secret access."""
import copy
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from ops_paths import ops_dir, require_release_branch
import subprocess
import uuid

ROOT=Path(__file__).resolve().parents[1]
OPS=ops_dir(ROOT)
OUT=ROOT/"worker/wrangler.mail-qa.jsonc"
NAME="uchiwa-production-mail-qa"
HOST=NAME+".uchiwa-design.workers.dev"
DB="feef6374-a800-4e51-85d6-127585558eef"

def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def expected(expires):
    c=load(ROOT/"worker/wrangler.candidate.jsonc")
    p=load(ROOT/"worker/wrangler.production.jsonc")
    sitekey=load(OPS/"mail-qa-turnstile.json")["sitekey"]
    assert c["name"]=="uchiwa-contact-candidate" and p["name"]=="uchiwa-site-production"
    assert c["assets"]=={"directory":"../dist","binding":"ASSETS","not_found_handling":"404-page","run_worker_first":True}
    assert str(uuid.UUID(DB))==DB and DB not in [x["database_id"] for z in (p,c) for x in z["d1_databases"]]
    assert sitekey.startswith("0x") and sitekey not in [z["vars"]["TURNSTILE_SITEKEY"] for z in (p,c)]
    assert c["vars"]["CONTACT_TEST_EMAIL"]=="uchiwa.cs@gmail.com"
    return {"name":NAME,"main":"mail-qa.mjs","compatibility_date":c["compatibility_date"],"workers_dev":True,"preview_urls":False,
        "assets":copy.deepcopy(c["assets"]),
        "d1_databases":[{"binding":"CONTACT_DB","database_name":NAME,"database_id":DB,"migrations_dir":"migrations"}],
        "vars":{"CANDIDATE_AUTH_HASH":c["vars"]["CANDIDATE_AUTH_HASH"],"CONTACT_ENABLED":"1","CONTACT_DAILY_LIMIT":"10",
        "CONTACT_HOSTNAME":HOST,"CONTACT_FROM":"info@uchiwa-design.net","CONTACT_TO":"info@uchiwa-design.net","CONTACT_REPLY_TO":"info@uchiwa-design.net",
        "CONTACT_TEST_EMAIL":"uchiwa.cs@gmail.com","TURNSTILE_SITEKEY":sitekey,"CONTACT_MONITOR_ENABLED":"0","MAIL_QA_EXPIRES":expires}}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raise-limit",action="store_true",help="Upgrade only the verified existing 1/day QA configuration to 10/day")
    args=parser.parse_args()
    require_release_branch(subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip())
    assert subprocess.run(["git","check-ignore","-q","worker/wrangler.mail-qa.jsonc"],cwd=ROOT).returncode==0
    assert not OUT.is_symlink()
    if OUT.exists():
        c=load(OUT)
        end=dt.datetime.fromisoformat(c["vars"]["MAIL_QA_EXPIRES"].replace("Z","+00:00"))
        assert dt.timedelta(0)<end-dt.datetime.now(dt.timezone.utc)<=dt.timedelta(hours=24)
        target=expected(c["vars"]["MAIL_QA_EXPIRES"])
        if args.raise_limit:
            old=copy.deepcopy(target)
            old["vars"]["CONTACT_DAILY_LIMIT"]="1"
            assert c==old, "Only the exact old 1/day configuration may be upgraded"
            backup=OPS/"wrangler.mail-qa.before-limit-10.jsonc"
            with backup.open("xb") as f:
                f.write(OUT.read_bytes())
            tmp=OUT.with_name(OUT.name+".limit-tmp")
            with tmp.open("x",encoding="utf-8") as f:
                json.dump(target,f,indent=2)
            os.replace(tmp,OUT)
            c=load(OUT)
        assert c==target
    else:
        assert not args.raise_limit, "Existing QA configuration required"
        end=dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=24)
        c=expected(end.isoformat(timespec="seconds").replace("+00:00","Z"))
        with OUT.open("x",encoding="utf-8") as f:
            json.dump(c,f,indent=2)
    print("Dedicated QA config PASS: auth, isolated DB/widget, fixed recipient, 10/day, expiry, no routes or cron")
