"""One explicit QA alert only. Never retry a POST; inspect D1 if uncertain."""
import json
import time
from pathlib import Path
from ops_paths import ops_dir
import requests
ROOT=Path(__file__).resolve().parents[1]
OPS=ops_dir(ROOT)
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
    # Read-only probes distinguish the new deployment from the previous
    # version. Do not POST until the same explicit ready state is seen twice.
    ready={"status":"ready","probe":"monitor-qa-v2","total":2,"emailBinding":True}
    consecutive=0
    for i in range(20):
        r=s.get(url,params={"check":i},headers={"Cache-Control":"no-cache"},timeout=15,allow_redirects=False)
        try: data=r.json()
        except ValueError: data=None
        consecutive=consecutive+1 if r.status_code==200 and data==ready else 0
        print("Readiness HTTP",r.status_code,"new version ready",data==ready,flush=True)
        if consecutive>=2: break
        time.sleep(3)
    else: raise SystemExit("New deployment not ready; no POST")
    # The previous attempt is preserved. Only allow this distinct trial
    # after the remote readiness confirms no D1 claim has ever been made.
    assert (OPS/"monitor-qa-live-attempt-20261210.json").is_file()
    with (OPS/"monitor-qa-live-v2-attempt-20261210.json").open("x",encoding="utf-8") as f:
        json.dump({"attempted":True,"worker":cfg["name"],"probe":"monitor-qa-v2"},f)
    r=s.post(url,headers={"Origin":BASE},json={"probe":"monitor-qa-v2"},timeout=30,allow_redirects=False)
    # Record a status and response classification even for Cloudflare edge
    # HTML/error pages. Never print response text, auth or private input.
    print("Monitor QA HTTP",r.status_code,"JSON content type",
          r.headers.get("Content-Type","").lower().startswith("application/json"),flush=True)
    try:
        result=r.json()
    except ValueError:
        raise SystemExit("Non-JSON response; inspect remote logs and D1, do not retry") from None
    print("Expected monitor success",result=={"status":"sent","total":2})
    assert r.status_code==200 and result=={"status":"sent","total":2}
