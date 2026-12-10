"""Read-only authenticated smoke tests for the explicitly named staging deployment."""
import base64
import concurrent.futures
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import requests

BASE = "https://uchiwa-contact-candidate.uchiwa-design.workers.dev"
root = Path("dist")
credentials = json.loads(Path(".astro/candidate-auth.json").read_text(encoding="utf-8"))
auth = (credentials["username"], credentials["password"])
manifest = json.loads(Path(".astro/cms-downloads.json").read_text(encoding="utf-8"))
ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
paths = [urlsplit(x.text).path for x in ET.parse(root / "sitemap-0.xml").findall(".//s:loc", ns)]
asset = next((root / "_astro").glob("*.css")).relative_to(root).as_posix()
media = next(p for p in (root / "cms-media").rglob("*") if p.is_file()).relative_to(root).as_posix()
report = {}

def check_response(r, expected):
    assert r.status_code == expected, (urlsplit(r.url).path, r.status_code, expected)
    assert "noindex" in r.headers.get("X-Robots-Tag", "").lower()
    assert "no-store" in r.headers.get("Cache-Control", "").lower()

for path in ["/", "/" + asset, "/" + media, "/sitemap-0.xml", "/api/contact/config", *manifest]:
    for credentials in [None, ("review", "incorrect")]:
        r = requests.get(BASE + path, auth=credentials, timeout=20, allow_redirects=False, stream=True)
        try:
            check_response(r, 401)
        finally:
            r.close()
report["auth_rejection"] = "PASS"

def check_page(path):
    with requests.get(BASE + path, auth=auth, timeout=25, allow_redirects=False, stream=True) as r:
        check_response(r, 200)
    return path

with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    report["pages_http_200"] = len(list(pool.map(check_page, paths)))
for path, expected in [("/preview/", 404), ("/api/preview-data", 404), ("/not-a-real-page-qa/", 404), ("/api/contact/config", 503)]:
    with requests.get(BASE + path, auth=auth, timeout=20, allow_redirects=False) as r:
        check_response(r, expected)
report["disabled_routes"] = "PASS"
for path, entry in manifest.items():
    with requests.get(BASE+path, auth=auth, timeout=90, stream=True) as r:
        check_response(r, 200)
        h = hashlib.sha256()
        n = 0
        for chunk in r.iter_content(65536):
            h.update(chunk)
            n += len(chunk)
        assert n == entry["bytes"] and h.hexdigest() == entry["sha256"]
    with requests.head(BASE+path, auth=auth, timeout=20) as r:
        check_response(r, 200)
        assert int(r.headers["Content-Length"]) == n
    b = entry["parts"][0]["bytes"]
    with requests.get(BASE+path, auth=auth, headers={"Range":f"bytes={b-32}-{b+31}"}, timeout=30) as r:
        check_response(r, 206)
        assert len(r.content) == 64
        part1 = root / entry["parts"][0]["url"].lstrip("/")
        part2 = root / entry["parts"][1]["url"].lstrip("/")
        with part1.open("rb") as f:
            f.seek(-32, 2)
            expected = f.read()
        with part2.open("rb") as f:
            expected += f.read(32)
        assert r.content == expected
report["zip_integrity_range_head"] = "PASS"
for path in ["/"+asset,"/"+media]:
    with requests.get(BASE+path, auth=auth, timeout=25) as r:
        check_response(r, 200)
        assert hashlib.sha256(r.content).digest() == hashlib.sha256((root/path.lstrip("/")).read_bytes()).digest()
report["sample_assets"] = "PASS"
Path("../local-cms-candidate-smoke.json").write_text(json.dumps(report, indent=2),encoding="utf-8")
print(json.dumps(report))
