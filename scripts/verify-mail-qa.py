"""Read-only smoke for the temporary browser test Worker. Never submits mail."""
import json
from pathlib import Path
from ops_paths import ops_dir
import requests

ROOT=Path(__file__).resolve().parents[1]
OPS=ops_dir(ROOT)
BASE="https://uchiwa-production-mail-qa.uchiwa-design.workers.dev"
cfg=json.loads((ROOT/"worker/wrangler.mail-qa.jsonc").read_text(encoding="utf-8-sig"))
auth=json.loads((OPS/"candidate-auth.json").read_text(encoding="utf-8-sig"))
assert cfg["name"]=="uchiwa-production-mail-qa" and cfg["main"]=="mail-qa.mjs"
with requests.Session() as s:
    s.trust_env=False
    for path in ("/","/contact/","/api/contact/config"):
        r=s.get(BASE+path,timeout=20,allow_redirects=False)
        assert r.status_code==401,(path,r.status_code)
        assert "noindex" in r.headers.get("X-Robots-Tag","")
    s.auth=(auth["username"],auth["password"])
    for path in ("/","/contact/"):
        r=s.get(BASE+path,timeout=20,allow_redirects=False)
        assert r.status_code==200,(path,r.status_code)
        assert "noindex" in r.headers.get("X-Robots-Tag","")
        assert "no-store" in r.headers.get("Cache-Control","")
        assert 'name="uchiwa-environment" content="candidate"' in r.text
        assert "googletagmanager.com" not in r.text
    r=s.get(BASE+"/api/contact/config",timeout=20,allow_redirects=False)
    assert r.status_code==200,("contact config",r.status_code)
    assert r.json()=={"sitekey":cfg["vars"]["TURNSTILE_SITEKEY"]}
    for path in ("/preview/","/api/preview-data/"):
        assert s.get(BASE+path,timeout=20,allow_redirects=False).status_code==404
print("Mail QA PASS: anonymous 401, authorized site/contact 200, real sitekey config 200, noindex/no-store, preview 404. No mail sent.")
