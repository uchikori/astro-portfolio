"""One explicit QA alert only. Never retry a POST; inspect D1 if uncertain."""
import json
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1]
OPS=ROOT.parent/"local-cms-ops"
BASE="https://uchiwa-production-mail-qa.uchiwa-design.workers.dev"
cfg=json.loads((ROOT/"worker/.wrangler/monitor-qa.jsonc").read_text(encoding="utf-8"))
assert cfg["name"]=="uchiwa-production-mail-qa" and cfg["main"]=="../mail-monitor-qa.mjs"
assert cfg["vars"]["CONTACT_ENABLED"]=="0" and cfg["vars"]["MONITOR_QA_ONCE"]=="1"
assert not cfg.get("routes") and not cfg.get("triggers")
auth=json.loads((OPS/"candidate-auth.json").read_text(encoding="utf-8-sig"))
with requests.Session() as s:
    s.trust_env=False
    url=BASE+"/api/monitor-qa"
    assert s.get(url,timeout=15,allow_redirects=False).status_code==401
    s.auth=(auth["username"],auth["password"])
    assert s.get(url,timeout=15,allow_redirects=False).status_code==404
    # Record before the only real attempt, even if the connection later fails.
    with (OPS/"monitor-qa-live-attempt-20261210.json").open("x",encoding="utf-8") as f:
        json.dump({"attempted":True,"worker":cfg["name"]},f)
    r=s.post(url,headers={"Origin":BASE},timeout=30,allow_redirects=False)
    # Record a status and response classification even for Cloudflare edge
    # HTML/error pages. Never print response text, auth or private input.
    print("Monitor QA HTTP",r.status_code,"JSON content type",
          r.headers.get("Content-Type","").lower().startswith("application/json"),flush=True)
    try:
        result=r.json()
    except ValueError:
        raise SystemExit("Non-JSON response; inspect remote logs and D1, do not retry") from None
    print("Expected monitor success",result=={"status":"sent","total":2"})
    assert r.status_code==200 and result=={"status":"sent","total":2}
