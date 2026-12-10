"""Generate an ignored, temporary QA-only monitor configuration. No deployment."""
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("mailqa",ROOT/"scripts/prepare-mail-qa.py")
qa=importlib.util.module_from_spec(spec)
spec.loader.exec_module(qa)
spec2=importlib.util.spec_from_file_location("prod",ROOT/"scripts/prepare-production-config.py")
prod=importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(prod)
assert subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()=="migration/local-wordpress"
c=qa.load(qa.OUT)
assert c==qa.expected(c["vars"]["MAIL_QA_EXPIRES"])
p=prod.expected_config()
assert prod.guard.load_json(prod.OUTPUT)==p
assert c["d1_databases"][0]["database_id"]==qa.DB
assert c["d1_databases"][0]["database_id"]!=p["d1_databases"][0]["database_id"]
c["main"]="../mail-monitor-qa.mjs"
c["assets"]["directory"]="../../dist"
c["d1_databases"][0]["migrations_dir"]="../migrations"
c["vars"].update(CONTACT_ENABLED="0",CONTACT_MONITOR_ENABLED="0",MONITOR_QA_ONCE="1",
    CONTACT_MONITOR_FROM=p["vars"]["CONTACT_MONITOR_FROM"],
    CONTACT_MONITOR_TO=p["vars"]["CONTACT_MONITOR_TO"])
c["send_email"]=p["send_email"]
out=ROOT/"worker/.wrangler/monitor-qa.jsonc"
assert subprocess.run(["git","check-ignore","-q",str(out.relative_to(ROOT))],cwd=ROOT).returncode==0
out.parent.mkdir(exist_ok=True)
with out.open("x",encoding="utf-8") as f:
    json.dump(c,f,indent=2)
print("Monitor QA config prepared: original isolated DB, fixed verified mail binding, contact off, no cron/route")
