import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

import cv2

from classify import classify, detector, regions, scan
from settings import BASE, ZONE
from settings import CAPTURE as capture
from settings import STATE as web


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


cache = BASE / "scores.json"
saved = json.loads(cache.read_text()) if cache.exists() else {}


def read(p):
    return json.loads(p.read_text())


left_limit, right_limit, bottom_limit = map(
    float, os.environ.get("BIRD_GATE", "0,100000,0").split(",")
)


def usable(d):
    x, y, r, b = d["box"]
    return (
        d["label"] == "bird"
        and r - x >= 100
        and b - y >= 80
        and d["score"] >= 0.45
        and left_limit <= (x + r) / 2 <= right_limit
        and b >= bottom_limit
    )


def process(folder, samples=None):
    group = folder.name
    if group in saved or not re.fullmatch("[0-9a-f]{32}", group) or folder.is_symlink():
        return
    meta = read(folder / "event.json")
    if meta.get("owner_deleted") or not meta.get("complete"):
        return
    times = {
        Path(f["path"]).name: datetime.fromisoformat(f["utc"]).timestamp() for f in meta["frames"]
    }

    def load(name):
        p = folder / "originals" / name
        if not re.fullmatch("[0-9]+[.]jpg", name) or not p.resolve().is_relative_to(
            folder.resolve()
        ):
            raise ValueError("unsafe frame")
        im = cv2.imread(str(p))
        if im is None:
            raise ValueError("missing frame")
        return im

    if samples is None:
        names = sorted(times, key=times.get)
        samples = [
            dict(file=n, **scan.analyze(detector, load(n), regions)) for n in scan.samples(names)
        ]
    rows = []
    for s in samples:
        hits = [d for d in s["detections"] if usable(d)]
        if hits:
            best = max(hits, key=lambda d: d["score"])
            rows.append(
                dict(
                    t=times[s["file"]],
                    file=s["file"],
                    score=best["score"],
                    box=best["box"],
                )
            )
    if len(rows) > 1 or (rows and rows[0]["score"] >= 0.60):
        for row in sorted(rows, key=lambda r: r["score"], reverse=True)[:2]:
            if row["score"] >= 0.5:
                row["pred"] = classify(load(row["file"]), row["box"])
    saved[group] = rows
    if len(saved) % 10 == 0 or not cache.exists():
        atomic_write(cache, saved)


def jobs():
    # Prioritize new captures before reusing prior evening detections.
    cutoff = os.environ.get("BIRD_START", "0001-01-01")
    today = datetime.now(ZONE).date().isoformat()
    for folder in sorted(capture.glob("????-??-??/*/event.json"), reverse=True):
        if folder.is_symlink() or not folder.resolve().is_relative_to(capture.resolve()):
            continue
        if folder.parent.name in saved:
            continue
        try:
            day = datetime.fromtimestamp(folder.stat().st_mtime, ZONE).date().isoformat()
        except FileNotFoundError:
            continue
        if day == today and folder.parent.parent.name >= cutoff:
            yield folder.parent, None
    queue = web / "review-queue.json"
    for entry in reversed(read(queue)["additional_roots"] if queue.exists() else []):
        root = Path(entry["path"])
        if (
            entry["date"][:10] < cutoff
            or "evening-runs" not in root.parts
            or not root.parent.joinpath("events.jsonl").is_file()
        ):
            continue
        for line in (root.parent / "events.jsonl").read_text().splitlines():
            e = json.loads(line)
            if not re.fullmatch("[0-9a-f]{32}", e["event"]) or e.get("errors"):
                continue
            if not e["candidate"]:
                saved.setdefault(e["event"], [])
            if e["event"] not in saved and e["candidate"] and (root / e["event"]).is_dir():
                yield root / e["event"], e["samples"]
    for folder in sorted(capture.glob("????-??-??/*/event.json"), reverse=True):
        if folder.parent.parent.name < cutoff:
            continue
        if folder.is_symlink() or not folder.resolve().is_relative_to(capture.resolve()):
            continue
        if folder.parent.name not in saved:
            yield folder.parent, None


if __name__ == "__main__":
    initial_count = len(saved)
    failed = 0
    for folder, samples in jobs():
        try:
            process(folder, samples)
        except (ValueError, OSError, KeyError) as exc:
            failed += 1
            print(folder.name, type(exc).__name__, flush=True)
    print("Processed", len(saved))
    if len(saved) != initial_count:
        atomic_write(cache, saved)
    if failed:
        raise SystemExit(1)
