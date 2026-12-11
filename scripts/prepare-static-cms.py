"""Prepare only the referenced CMS media for a static publication candidate."""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

HOSTS = {"shin-pf.local", "shin-pf.uchiwa-design.net"}
SITE = "https://www.uchiwa-design.net"
LIMIT = 25 * 1024 * 1024
CHUNK = 16 * 1024 * 1024
EXTS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".mp4", ".webm", ".zip", ".pdf"}
OBSOLETE = {
    "movie/fresnel_back.mov": "movie/fresnel_back.webm",
    "movie/kv.mp4": "movie/kv_converted.mp4",
    "movie/kv_noise.mp4": "movie/kv_noise_converted.mp4",
}
ATTR = re.compile(r"""(?P<key>[^\s=<>/"']+)\s*=\s*(?P<q>["'])(?P<value>.*?)(?P=q)""", re.S)
URL = re.compile(r"""(?:https?:)?//(?:shin-pf\.local|shin-pf\.uchiwa-design\.net)(?=[:/]|$)[^\s"'<>\\,]*""", re.I)


def safe_file(base, relative):
    parts = relative.split("/")
    if not parts or any(not x or x in {".", ".."} or "\\" in x or ":" in x for x in parts):
        raise ValueError(f"Unsafe path: {relative!r}")
    target = base.joinpath(*parts).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"Path escapes source: {relative!r}")
    return target


class Mapper:
    def __init__(self, root, uploads):
        self.root, self.uploads = root, uploads
        self.media = {}
        self.routes = set()

    def url(self, value, absolute=False, page_link=False):
        parsed = urlsplit(value)
        if parsed.hostname not in HOSTS or parsed.scheme not in {"", "http", "https"}:
            return value
        if parsed.username or parsed.password or parsed.port:
            raise ValueError("Unexpected credentials/port in CMS URL")
        path = unquote(parsed.path, errors="strict")
        if path.startswith("/wp-content/uploads/"):
            rel = path.removeprefix("/wp-content/uploads/")
            source = safe_file(self.uploads, rel)
            if source.suffix.lower() not in EXTS or not source.is_file():
                raise ValueError(f"Unsupported or missing referenced media: {rel}")
            public = "/cms-media/" + quote(rel, safe="/-._~")
            self.media[public] = source
        elif page_link:
            rel = path.strip("/")
            if rel and not safe_file(self.root, rel + "/index.html").is_file():
                raise ValueError(f"CMS link has no generated page: {path}")
            if not rel and not (self.root / "index.html").is_file():
                raise ValueError("Missing home page")
            public = "/" + quote(rel, safe="/-._~") + ("/" if rel else "")
            self.routes.add(public)
        else:
            raise ValueError(f"Unexpected CMS URL in media/metadata: {path}")
        return urlunsplit(("https", urlsplit(SITE).netloc, public, parsed.query, parsed.fragment)) if absolute else urlunsplit(("", "", public, parsed.query, parsed.fragment))


class Rewriter(HTMLParser):
    def __init__(self, source, mapper):
        super().__init__(convert_charrefs=False)
        self.source, self.mapper = source, mapper
        self.offsets = [0] + [m.end() for m in re.finditer("\n", source)]
        self.changes = []
        self.ld = False

    def source_offset(self):
        line, col = self.getpos()
        return self.offsets[line - 1] + col

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        raw = self.get_starttag_text()
        self.ld = tag == "script" and attrs.get("type") == "application/ld+json"
        def replace(m):
            key, value = m["key"].lower(), m["value"]
            absolute = tag == "meta" and key == "content" and (attrs.get("property") or attrs.get("name") or "") in {"og:image", "og:image:url", "twitter:image"}
            if key not in {"src", "srcset", "data-src", "data-srcset", "poster", "href"} and not absolute:
                return m[0]
            if not URL.search(value):
                return m[0]
            def sub(u):
                mapped = self.mapper.url(html.unescape(u[0]), absolute=absolute, page_link=(tag == "a" and key == "href"))
                return html.escape(mapped, quote=True)
            new = URL.sub(sub, value)
            return m[0][:m.start("value")-m.start()] + new + m[0][m.end("value")-m.start():]
        updated = ATTR.sub(replace, raw)
        if raw != updated:
            start = self.source_offset()
            self.changes.append((start, start + len(raw), updated))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.ld = False

    def handle_endtag(self, tag):
        if tag == "script":
            self.ld = False

    def handle_data(self, data):
        if not self.ld or not URL.search(data):
            return
        def visit(obj):
            if isinstance(obj, dict):
                return {k: visit(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [visit(v) for v in obj]
            if isinstance(obj, str) and URL.fullmatch(obj):
                return self.mapper.url(obj, absolute=True)
            return obj
        new = json.dumps(visit(json.loads(data)), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        start = self.source_offset()
        self.changes.append((start, start + len(data), new))

    def result(self):
        self.feed(self.source)
        self.close()
        result = self.source
        for start, end, new in reversed(self.changes):
            result = result[:start] + new + result[end:]
        return result


def prepare(root, uploads, manifest_path):
    mapper = Mapper(root, uploads)
    html_changes = {}
    for p in sorted(root.rglob("*.html")):
        text = p.read_text(encoding="utf-8")
        new = Rewriter(text, mapper).result()
        if new != text:
            html_changes[p] = new
    if not mapper.media:
        raise ValueError("No CMS media references found. Run on a fresh Astro build.")
    for url, source in mapper.media.items():
        if source.stat().st_size > LIMIT and source.suffix.lower() != ".zip":
            raise ValueError(f"Large media needs explicit handling: {url}")
    for old, replacement in OBSOLETE.items():
        if not (root / old).exists():
            continue
        if not (root / replacement).is_file():
            raise ValueError(f"Missing video replacement: {replacement}")
        for p in root.rglob("*"):
            if p.is_file() and p.suffix.lower() in {".html", ".js", ".css", ".json", ".svg", ".mjs"}:
                if ("/" + old) in p.read_text(encoding="utf-8", errors="replace"):
                    raise ValueError(f"Original video still referenced: {old} in {p.relative_to(root)}")

    manifest = {}
    for url, source in sorted(mapper.media.items()):
        target = safe_file(root, unquote(url).lstrip("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.stat().st_size <= LIMIT:
            shutil.copyfile(source, target)
            continue
        digest = hashlib.sha256()
        parts = []
        with source.open("rb") as f:
            while data := f.read(CHUNK):
                digest.update(data)
                # Names depend on content, so stale CDN assets cannot alter the archive.
                key = hashlib.sha256(data).hexdigest()
                part = f"/_cms-parts/{key}.bin"
                dest = safe_file(root, part.lstrip("/"))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                parts.append({"url": part, "bytes": len(data), "sha256": key})
        manifest[url] = {"name": source.name, "bytes": source.stat().st_size, "sha256": digest.hexdigest(), "parts": parts}

    for p, content in html_changes.items():
        p.write_text(content, encoding="utf-8", newline="")
    for old in OBSOLETE:
        (root / old).unlink(missing_ok=True)
    # Remove inert preview artifacts; the actual cloud 404 behavior must be tested.
    for path in ("preview/index.html", "api/preview-data"):
        p = root / path
        if p.is_file() and p.read_bytes() == b"Not found":
            p.unlink()
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"rewritten_pages": len(html_changes), "media": len(mapper.media), "routes": len(mapper.routes), "split_downloads": len(manifest)}, ensure_ascii=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--uploads", type=Path, default=Path(os.environ.get("WP_CMS_UPLOADS_DIR", r"D:\Local Wp Sites\shin-pf\app\public\wp-content\uploads")))
    cli.add_argument("--manifest", type=Path, default=Path(".astro/cms-downloads.json"))
    cli.add_argument("--legacy-redirect", action="store_true")
    args = cli.parse_args()
    root, uploads, manifest = args.directory.resolve(strict=True), args.uploads.resolve(strict=True), args.manifest.resolve()
    if not root.is_dir() or not uploads.is_dir() or manifest.is_relative_to(root):
        cli.error("Invalid directories or manifest inside public output")
    prepare(root, uploads, manifest)
    if args.legacy_redirect:
        if not (root / "web-tips/1582/index.html").is_file() or (root / "web-tips/1970/index.html").exists():
            raise ValueError("Legacy redirect target missing or old path is a published page")
        redirect = root / "_redirects"
        expected = "/web-tips/1970/ /web-tips/1582/ 308\n"
        if redirect.exists() and redirect.read_text(encoding="utf-8") != expected:
            raise ValueError("Existing redirect configuration differs; review before overwriting")
        redirect.write_text(expected, encoding="utf-8", newline="\n")
