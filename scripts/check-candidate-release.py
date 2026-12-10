"""Candidate release checks; read-only public CMS queries, no deploy or secrets in output."""
import json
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
            response = session.post("http://shin-pf.local/graphql", json={"query":query,"variables":{"after":after}}, timeout=30, allow_redirects=False)
            response.raise_for_status()
            data = response.json()
            if data.get("errors") or not data.get("data", {}).get(field):
                raise RuntimeError("Public GraphQL query failed")
            connection = data["data"][field]
            for node in connection["nodes"]:
                id_ = node["databaseId"]
                if not isinstance(id_, int) or id_ <= 0 or id_ in ids:
                    raise RuntimeError("Invalid or duplicate CMS ID")
                ids.add(id_)
            if not connection["pageInfo"]["hasNextPage"]:
                break
            after = connection["pageInfo"]["endCursor"]
            if not after or after in cursors:
                raise RuntimeError("Invalid CMS pagination")
            cursors.add(after)
        else:
            raise RuntimeError("CMS pagination limit reached")
        if not ids:
            raise RuntimeError("Unexpectedly empty public collection")
        result[prefix] = ids
    return result

def inspect(ids):
    if not DIST.is_dir():
        raise RuntimeError("dist missing")
    paths = set()
    for file in DIST.glob("sitemap-*.xml"):
        for loc in ET.parse(file).findall(".//s:url/s:loc", NS):
            url = urlsplit(loc.text)
            if url.scheme != "https" or url.hostname != "www.uchiwa-design.net" or url.query or url.fragment:
                raise RuntimeError("Unexpected sitemap origin or URL")
            if url.path in paths:
                raise RuntimeError("Duplicate sitemap URL")
            paths.add(url.path)
            if not (DIST / url.path.lstrip("/") / "index.html").is_file():
                raise RuntimeError("Missing sitemap page")
    if not paths:
        raise RuntimeError("No sitemap entries")
    counts = {}
    for prefix, expected in ids.items():
        matches = {int(m.group(1)) for path in paths if (m := re.fullmatch(f"/{prefix}/(\\d+)/", path))}
        actual = {int(p.parent.name) for p in (DIST/prefix).glob("*/index.html") if p.parent.name.isdecimal()}
        if matches != expected or actual != expected:
            raise RuntimeError("CMS published ID mismatch for " + prefix)
        counts[prefix] = len(expected)
    if any("/preview" in x for x in paths) or (DIST/"preview/index.html").is_file() or (DIST/"api/preview-data").is_file():
        raise RuntimeError("Preview must never be published")
    if any(p.is_file() for folder in [DIST/"preview", DIST/"api"] for p in folder.rglob("*")):
        raise RuntimeError("Unexpected server route file in public dist")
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
    for p in DIST.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(DIST)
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
                if b"googletagmanager.com" in data or b"pagead2.googlesyndication.com/pagead/js/adsbygoogle.js" in data or b"/_vercel/insights" in data:
                    raise RuntimeError("Tracking code in candidate HTML")
                if p.name == "index.html" and b'name="uchiwa-environment" content="candidate"' not in data:
                    raise RuntimeError("Missing candidate build marker")
    return {"published":counts,"sitemap_pages":len(paths),"html":html,"candidate_tracking":"PASS","private_files_and_configured_values":"PASS"}

if __name__ == "__main__":
    try:
        print(json.dumps(inspect(public_ids()), ensure_ascii=True))
    except Exception as exc:
        # Do not expose response bodies or private values.
        print("Release check failed: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__))
        raise SystemExit(1)
