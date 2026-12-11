"""Public, non-secret build identity; unique even when only CMS content changes."""
import datetime as dt
import json
import re
from pathlib import Path
import uuid

NAME = "build-info.json"
META = "uchiwa-build-id"
HEAD = re.compile(rb"<head(?:\s[^>]*)?>", re.I)


def validate(info):
    if not isinstance(info, dict) or set(info) != {"build_id", "built_at"}:
        raise ValueError("Invalid build information")
    value = info["build_id"]
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("Invalid build ID")
    date = info["built_at"]
    if not isinstance(date, str) or not date.endswith("Z"):
        raise ValueError("Invalid build timestamp")
    dt.datetime.fromisoformat(date.replace("Z", "+00:00"))
    return info


def meta_bytes(info):
    return ('<meta name="' + META + '" content="' + validate(info)["build_id"] + '">').encode("ascii")


def read(root):
    return validate(json.loads((root / NAME).read_text(encoding="utf-8")))


def stamp(root):
    if not root.is_dir() or root.is_symlink() or (root / NAME).exists():
        raise RuntimeError("Fresh production output required for build stamp")
    info = {"build_id": str(uuid.uuid4()),
            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    tag = meta_bytes(info)
    pages = sorted(root.rglob("*.html"))
    if not pages:
        raise RuntimeError("No HTML to stamp")
    for path in pages:
        if path.is_symlink():
            raise RuntimeError("Linked HTML file")
        data = path.read_bytes()
        if META.encode("ascii") in data or not HEAD.search(data):
            raise RuntimeError("Unexpected HTML build stamp or missing head")
        data = HEAD.sub(lambda m: m.group() + tag, data, count=1)
        path.write_bytes(data)
    with (root / NAME).open("x", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=True)
        f.write("\n")
    return info


if __name__ == "__main__":
    print(json.dumps(stamp(Path(__file__).resolve().parents[1] / "dist-production")))
