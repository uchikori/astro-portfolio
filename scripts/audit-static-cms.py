"""Read-only audit of a local CMS static build; no network or uploads."""
import argparse
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class AssetParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []
        self.ld = False

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        self.ld = tag == "script" and props.get("type") == "application/ld+json"
        for name, value in attrs:
            if not value:
                continue
            if name in {"src", "poster", "data-src", "data-tex", "data-tex-2", "href"}:
                self.urls.append(value)
            elif name in {"srcset", "data-srcset"} and not value.startswith("data:"):
                self.urls.extend(x.strip().split()[0] for x in value.split(",") if x.strip())
            elif tag == "meta" and name == "content" and (props.get("property") or props.get("name")) in {"og:image", "og:image:url", "twitter:image"}:
                self.urls.append(value)

    def handle_endtag(self, tag):
        if tag == "script":
            self.ld = False

    def handle_data(self, data):
        if not self.ld:
            return
        def collect(obj):
            if isinstance(obj, str):
                self.urls.append(obj)
            elif isinstance(obj, dict):
                for item in obj.values():
                    collect(item)
            elif isinstance(obj, list):
                for item in obj:
                    collect(item)
        collect(json.loads(data))


def audit(root, manifest=None):
    manifest = manifest or {}
    files = [p for p in root.rglob("*") if p.is_file()]
    html = [p for p in files if p.suffix.lower() == ".html"]
    hosts = ("shin-pf.local", "shin-pf.uchiwa-design.net")
    host_pages = {h: [] for h in hosts}
    counts = Counter()
    missing = set()
    generated = set()
    media = set()
    missing_media = set()
    invalid_downloads = []
    valid_downloads = set()
    for url, entry in manifest.items():
        try:
            assert url.startswith("/cms-media/") and url.endswith(".zip")
            full_hash = hashlib.sha256()
            total = 0
            for part in entry["parts"]:
                assert re.fullmatch(r"/_cms-parts/[a-f0-9]{64}\.bin", part["url"])
                target = (root / part["url"].lstrip("/")).resolve()
                assert target.is_relative_to(root)
                data = target.read_bytes()
                assert len(data) == part["bytes"] and len(data) <= 25 * 1024 * 1024
                assert hashlib.sha256(data).hexdigest() == part["sha256"]
                assert part["url"] == "/_cms-parts/" + part["sha256"] + ".bin"
                full_hash.update(data)
                total += len(data)
            assert total == entry["bytes"] and full_hash.hexdigest() == entry["sha256"]
            valid_downloads.add(url)
        except (AssertionError, OSError, KeyError, TypeError, ValueError):
            invalid_downloads.append(url)
    for p in files:
        if p.suffix.lower() not in {".html", ".js", ".css", ".json", ".xml", ".txt", ".svg", ".mjs"}:
            continue
        rel = p.relative_to(root).as_posix()
        source = p.read_text(encoding="utf-8", errors="replace")
        # Includes metadata and raw HTML, not only DOM media attributes.
        for h in hosts:
            n = source.lower().count(h)
            if n:
                counts[h] += n
                host_pages[h].append(rel)
        if p.suffix.lower() != ".html":
            continue
        parser = AssetParser()
        parser.feed(source)
        for url in parser.urls:
            parsed = urlsplit(url)
            if parsed.hostname in {None, "www.uchiwa-design.net"} and parsed.path.startswith("/cms-media/"):
                path = unquote(parsed.path)
                media.add(path)
                target = (root / path.lstrip("/")).resolve()
                if parsed.path not in valid_downloads and (not target.is_relative_to(root) or not target.is_file()):
                    missing_media.add(path)
            if not url.startswith("/_astro/"):
                continue
            path = unquote(urlsplit(url).path)
            generated.add(path)
            target = (root / path.lstrip("/")).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                missing.add(path)
    large = [
        {"path": p.relative_to(root).as_posix(), "bytes": p.stat().st_size}
        for p in files if p.stat().st_size > 25 * 1024 * 1024
    ]
    return {
        "root": str(root),
        "files": len(files),
        "html": len(html),
        "bytes": sum(p.stat().st_size for p in files),
        "cms_host_occurrences": dict(counts),
        "cms_host_files": host_pages,
        "generated_asset_urls": len(generated),
        "missing_generated_assets": sorted(missing),
        "cms_media_urls": len(media),
        "missing_cms_media": sorted(missing_media),
        "verified_split_downloads": len(valid_downloads),
        "invalid_split_downloads": sorted(invalid_downloads),
        "over_25_mib": sorted(large, key=lambda x: x["path"]),
        "sitemaps": [p.relative_to(root).as_posix() for p in files if p.name.startswith("sitemap") and p.suffix == ".xml"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--report", type=Path)
    cli.add_argument("--manifest", type=Path, default=Path(".astro/cms-downloads.json"))
    args = cli.parse_args()
    root = args.directory.resolve(strict=True)
    if not root.is_dir():
        cli.error("directory is not a folder")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest.is_file() else {}
    report = audit(root, manifest)
    # The report itself belongs outside the static output.
    if args.report:
        report_path = args.report.resolve()
        if report_path.is_relative_to(root):
            cli.error("report must be outside the public output")
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"cms_host_files", "missing_generated_assets"}}, ensure_ascii=True))
    print("CMS host files:", {k: len(v) for k, v in report["cms_host_files"].items()})
    print("Missing generated assets:", len(report["missing_generated_assets"]))
    if not report["html"] or report["cms_host_occurrences"] or report["missing_generated_assets"] or report["missing_cms_media"] or report["invalid_split_downloads"] or report["over_25_mib"] or report["files"] > 20000 or not report["sitemaps"]:
        raise SystemExit(1)
