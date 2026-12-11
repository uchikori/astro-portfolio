"""Candidate release checks; read-only public CMS queries, no deploy or secrets in output."""
import json
import argparse
import re
from pathlib import Path
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import requests

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
NS = {"s":"http://www.sitemaps.org/schemas/sitemap/0.9"}

def public_ids():
    result = {}
    session = requests.Session()
    session.trust_env = False
    for field, prefix in [("allWebTips", "web-tips"), ("posts", "works")]:
        after = None
        ids = set()
        cursors = set()
        for _ in range(100):
            query = "query Audit($after: String) { " + field + "(first:100, after:$after) { pageInfo { hasNextPage endCursor } nodes { databaseId } } }"
            try:
                response = session.post("http://shin-pf.local/graphql", json={"query":query,"variables":{"after":after}}, timeout=30, allow_redirects=False)
            except requests.exceptions.RequestException:
                raise RuntimeError("Local WordPress (shin-pf) is unavailable. Start the site in Local and retry.") from None
            if response.status_code != 200:
                raise RuntimeError("Local WordPress GraphQL returned HTTP " + str(response.status_code))
            response.raise_for_status()
            data = response.json()
            if data.get("errors") or not data.get("data", {}).get(field):
                raise RuntimeError("Public GraphQL query failed")
            connection = data["data"][field]
            if not isinstance(connection, dict) or not isinstance(connection.get("nodes"), list) or not isinstance(connection.get("pageInfo"), dict) or not isinstance(connection["pageInfo"].get("hasNextPage"), bool):
                raise RuntimeError("Invalid CMS response")
            for node in connection["nodes"]:
                id_ = node["databaseId"]
                if type(id_) is not int or id_ <= 0 or id_ in ids:
                    raise RuntimeError("Invalid or duplicate CMS ID")
                ids.add(id_)
            if not connection["pageInfo"]["hasNextPage"]:
                break
            after = connection["pageInfo"]["endCursor"]
            if not isinstance(after, str) or not after or after in cursors:
                raise RuntimeError("Invalid CMS pagination")
            cursors.add(after)
        else:
            raise RuntimeError("CMS pagination limit reached")
        if not ids:
            raise RuntimeError("Unexpectedly empty public collection")
        result[prefix] = ids
    return result

def inspect(ids, dist=DIST, production=False, require_redirect=False):
    if not dist.is_dir():
        raise RuntimeError("dist missing")
    if (dist/"ads.txt").read_bytes().strip() != b"google.com, pub-3842486595943279, DIRECT, f08c47fec0942fa0":
        raise RuntimeError("Missing or incorrect ads.txt seller record")
    paths = set()
    for file in dist.glob("sitemap-*.xml"):
        for loc in ET.parse(file).findall(".//s:url/s:loc", NS):
            url = urlsplit(loc.text)
            if url.scheme != "https" or url.hostname != "www.uchiwa-design.net" or url.query or url.fragment:
                raise RuntimeError("Unexpected sitemap origin or URL")
            if url.path in paths:
                raise RuntimeError("Duplicate sitemap URL")
            paths.add(url.path)
            if not (dist / url.path.lstrip("/") / "index.html").is_file():
                raise RuntimeError("Missing sitemap page")
    if not paths:
        raise RuntimeError("No sitemap entries")
    counts = {}
    for prefix, expected in ids.items():
        matches = {int(m.group(1)) for path in paths if (m := re.fullmatch(f"/{prefix}/(\\d+)/", path))}
        actual = {int(p.parent.name) for p in (dist/prefix).glob("*/index.html") if p.parent.name.isdecimal()}
        if matches != expected or actual != expected:
            raise RuntimeError("CMS published ID mismatch for " + prefix)
        counts[prefix] = len(expected)
    if any("/preview" in x for x in paths) or (dist/"preview/index.html").is_file() or (dist/"api/preview-data").is_file():
        raise RuntimeError("Preview must never be published")
    if any(p.is_file() for folder in [dist/"preview", dist/"api"] for p in folder.rglob("*")):
        raise RuntimeError("Unexpected server route file in public dist")
    if require_redirect or production:
        if (dist/"_redirects").read_text(encoding="utf-8") != "/web-tips/1970/ /web-tips/1582/ 308\n" or "/web-tips/1582/" not in paths or "/web-tips/1970/" in paths:
            raise RuntimeError("Legacy redirect mismatch")
    secrets = []
    for env_file in [ROOT/".env", ROOT/".env.local", ROOT/".env.production", ROOT/".env.production.local"]:
        if not env_file.is_file():
            continue
        env = env_file.read_text(encoding="utf-8-sig")
        for line in env.splitlines():
            match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
            if match and re.search(r"PASSWORD|PRIVATE_KEY|TOKEN|SECRET|API_KEY", match.group(1)):
                value = match.group(2).strip().strip('"').strip("'")
                if len(value) >= 12:
                    secrets.append(value.encode("utf-8"))
    conf = json.loads((ROOT/"worker/wrangler.candidate.jsonc").read_text(encoding="utf-8-sig"))
    secrets.append(conf["vars"]["CANDIDATE_AUTH_HASH"].encode())
    text_types = {".html",".js",".mjs",".css",".json",".xml",".svg",".txt",".map"}
    forbidden = {".wpress",".sql",".sqlite",".db",".pem",".key",".pfx",".p12"}
    html = 0
    for p in dist.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(dist)
        if p.suffix.lower() in forbidden or p.name.startswith(".env") or any(x in {".git",".astro",".wrangler","backups"} for x in rel.parts):
            raise RuntimeError("Private or backup file in dist")
        if p.suffix.lower() in text_types:
            data = p.read_bytes()
            if b"uchiwa_local_preview_read" in data or b"uchiwa_preview_snapshot" in data:
                raise RuntimeError("Local preview implementation in public assets")
            if any(secret in data for secret in secrets):
                raise RuntimeError("Sensitive configured value in output")
            if p.suffix.lower() == ".html":
                html += 1
                if b"/_vercel/insights" in data:
                    raise RuntimeError("Legacy analytics in static HTML")
                gtm = b"googletagmanager.com" in data
                ads = b"pagead2.googlesyndication.com/pagead/js/adsbygoogle.js" in data
                ads_marker = b'name="uchiwa-adsense"' in data
                if re.search(rb'<script\b[^>]*\bsrc=["\'][^"\']*pagead2\.googlesyndication\.com', data, re.I) or re.search(rb'adsbygoogle\s*\|\|\s*\[\]\s*\)\s*\.push', data):
                    raise RuntimeError("AdSense must initialize after the site loader")
                if not production and (gtm or ads or ads_marker):
                    raise RuntimeError("Tracking code in candidate HTML")
                marker = b'name="uchiwa-environment" content="production"' if production else b'name="uchiwa-environment" content="candidate"'
                if p.name == "index.html" and marker not in data:
                    raise RuntimeError("Missing target build marker")
                if production and p.name == "index.html" and (not gtm or not ads or not ads_marker or b"GTM-TXSC6XJ" not in data or b'name="uchiwa-environment" content="candidate"' in data):
                    raise RuntimeError("Missing production tracking or mixed build")
    return {"published":counts,"sitemap_pages":len(paths),"html":html,("production_tracking_markup" if production else "candidate_tracking"):"PASS","private_files_and_configured_values":"PASS"}

if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("--cms-only", action="store_true", help="Check Local is running before changing build output")
        parser.add_argument("--production", action="store_true")
        parser.add_argument("--require-redirect", action="store_true")
        args = parser.parse_args()
        ids = public_ids()
        report = {"published": {k: len(v) for k, v in ids.items()}} if args.cms_only else inspect(ids, ROOT/"dist-production" if args.production else DIST, args.production, args.require_redirect)
        print(json.dumps(report, ensure_ascii=True))
    except Exception as exc:
        # Do not expose response bodies or private values.
        print("Release check failed: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__))
        raise SystemExit(1)
