"""Read-only audit of a local CMS static build; no network or uploads."""
import argparse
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

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if not value:
                continue
            if name in {"src", "poster", "data-src", "data-tex", "data-tex-2", "href"}:
                self.urls.append(value)
            elif name in {"srcset", "data-srcset"} and not value.startswith("data:"):
                self.urls.extend(x.strip().split()[0] for x in value.split(",") if x.strip())


def audit(root):
    files = [p for p in root.rglob("*") if p.is_file()]
    html = [p for p in files if p.suffix.lower() == ".html"]
    hosts = ("shin-pf.local", "shin-pf.uchiwa-design.net")
    host_pages = {h: [] for h in hosts}
    counts = Counter()
    missing = set()
    generated = set()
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
        "over_25_mib": sorted(large, key=lambda x: x["path"]),
        "sitemaps": [p.relative_to(root).as_posix() for p in files if p.name.startswith("sitemap") and p.suffix == ".xml"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--report", type=Path)
    args = cli.parse_args()
    root = args.directory.resolve(strict=True)
    if not root.is_dir():
        cli.error("directory is not a folder")
    report = audit(root)
    # The report itself belongs outside the static output.
    if args.report:
        report_path = args.report.resolve()
        if report_path.is_relative_to(root):
            cli.error("report must be outside the public output")
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"cms_host_files", "missing_generated_assets"}}, ensure_ascii=True))
    print("CMS host files:", {k: len(v) for k, v in report["cms_host_files"].items()})
    print("Missing generated assets:", len(report["missing_generated_assets"]))
    if not report["html"] or report["cms_host_occurrences"] or report["missing_generated_assets"] or report["over_25_mib"] or report["files"] > 20000 or not report["sitemaps"]:
        raise SystemExit(1)
