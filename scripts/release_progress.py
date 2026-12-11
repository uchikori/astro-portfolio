"""Milestone-based progress, not a prediction of elapsed time."""
import re


def show(percent, label):
    percent = max(0, min(100, int(percent)))
    blocks = percent * 20 // 100
    print(f"[{'#' * blocks}{'-' * (20 - blocks)}] {percent:3d}%（工程の目安） {label}", flush=True)


def image_count(log_path):
    # Astro emits actual image optimization counters. Read only a bounded tail.
    with log_path.open("rb") as f:
        f.seek(max(0, log_path.stat().st_size - 65536))
        tail = f.read()
    matches = re.findall(rb"/_astro/[^\r\n]*\((\d+)/(\d+)\)", tail)
    if matches:
        done, total = map(int, matches[-1])
        if 0 < done <= total:
            return done, total
    return None
