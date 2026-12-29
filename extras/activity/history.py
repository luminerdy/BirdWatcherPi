"""Backfill a separate historical index without competing with the live writer."""

import json
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import worker as w
from frames import roots
from settings import BASE, CAPTURE, STATE, ZONE


def history():
    path = BASE / "history.json"

    def read(p, default):
        return w.read(p) if p.exists() else default

    config = w.read(BASE / "history-sources.json")
    cutoff = config["before"]
    previous = read(path, {})
    rows = previous.get("scores", {})
    done = set(previous.get("scanned", []))
    live = set(w.saved)
    seen = set()
    pending = {}
    days = set()
    skipped = {}
    hidden = set(read(STATE / "hidden-groups.json", []))
    excluded = set()
    if (STATE / "selections.sqlite3").exists():
        with sqlite3.connect((STATE / "selections.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
            excluded = {x[0] for x in db.execute("select id from no_bird")}

    def skip(group, reason):
        skipped[group] = reason
        rows.pop(group, None)

    def event(folder):
        group = folder.name
        if folder.is_symlink() or (folder / "event.json").is_symlink():
            raise ValueError("unsafe")
        m = w.read(folder / "event.json")
        if (
            m.get("owner_deleted")
            or not m.get("complete")
            or m["event_id"] != group
            or group in hidden
        ):
            skip(group, "incomplete, removed or hidden")
            return {}
        times = {
            Path(f["path"]).name: datetime.fromisoformat(f["utc"]).timestamp() for f in m["frames"]
        }
        days.update(datetime.fromtimestamp(t, ZONE).date().isoformat() for t in times.values())
        return times

    def add(group, folder, items):
        if not items:
            return
        old = {r["file"]: r["pred"] for r in rows.get(group, []) if r.get("pred")}
        for r in items:
            if r["file"] in old:
                r["pred"] = old[r["file"]]
        rows[group] = items
        eligible = sorted(
            [r for r in items if r["score"] >= 0.50 and group + "/" + r["file"] not in excluded],
            key=lambda r: r["score"],
            reverse=True,
        )
        if len(eligible) >= 2:
            for r in eligible[:2]:
                if not r.get("pred"):
                    pending[group, r["file"]] = (folder, r)

    for root in roots(STATE):
        manifest = root.parent / "events.jsonl"
        if not manifest.is_file():
            continue
        for line in manifest.read_text().splitlines():
            e = json.loads(line)
            group = e["event"]
            if not re.fullmatch("[0-9a-f]{32}", group) or group in live or e.get("errors"):
                continue
            seen.add(group)
            if not e["candidate"]:
                continue
            folder = root / group
            try:
                times = event(folder)
                hits = []
                for s in e["samples"]:
                    name = s["file"]
                    if name not in times or not re.fullmatch("[0-9]+[.]jpg", name):
                        continue
                    good = [
                        d
                        for d in s["detections"]
                        if d["label"] == "bird"
                        and d["score"] >= 0.45
                        and d["box"][2] - d["box"][0] >= 100
                        and d["box"][3] - d["box"][1] >= 80
                    ]
                    if good:
                        d = max(good, key=lambda d: d["score"])
                        hits.append(dict(t=times[name], file=name, score=d["score"], box=d["box"]))
                add(group, folder, hits)
            except (ValueError, KeyError, OSError) as exc:
                skip(group, type(exc).__name__)
    missing = []
    for parent in [CAPTURE, *map(Path, config.get("captures", []))]:
        for p in sorted(parent.glob("????-??-??/*/event.json")):
            folder = p.parent
            group = folder.name
            if (
                folder.parent.name >= cutoff
                or not re.fullmatch("[0-9a-f]{32}", group)
                or group in live
            ):
                continue
            if not p.resolve().is_relative_to(parent.resolve()):
                continue
            try:
                if not event(folder) or group in seen:
                    continue
                if group in done:
                    add(group, folder, rows.get(group, []))
                else:
                    missing.append(folder)
            except (OSError, ValueError, KeyError) as exc:
                skip(group, type(exc).__name__)

    def publish(status):
        data = dict(
            scores=rows,
            days=sorted(days),
            scanned=sorted(done),
            archived=len(seen),
            skipped=skipped,
            remaining=len(missing),
            crops=len(pending),
            status=status,
            updated=time.time(),
        )
        w.atomic_write(path, data)
        print(
            status,
            len(seen),
            len(rows),
            len(days),
            len(missing),
            len(pending),
            len(skipped),
            flush=True,
        )

    publish("Processing history")
    import cv2

    last = time.monotonic()
    while missing or pending:
        if missing:
            folder = missing.pop()
            group = folder.name
            try:
                times = event(folder)
                hits = []
                for name in w.scan.samples(sorted(times, key=times.get)):
                    frame = folder / "originals" / name
                    if not re.fullmatch("[0-9]+[.]jpg", name) or not frame.resolve().is_relative_to(
                        folder.resolve()
                    ):
                        raise ValueError("unsafe")
                    image = cv2.imread(str(frame))
                    if image is None:
                        raise ValueError("unreadable")
                    det = w.detector.analyze(image)["detections"]
                    good = [
                        d
                        for d in det
                        if d["label"] == "bird"
                        and d["score"] >= 0.45
                        and d["box"][2] - d["box"][0] >= 100
                        and d["box"][3] - d["box"][1] >= 80
                    ]
                    if good:
                        d = max(good, key=lambda d: d["score"])
                        hits.append(dict(t=times[name], file=name, score=d["score"], box=d["box"]))
                add(group, folder, hits)
                done.add(group)
            except (ValueError, OSError, KeyError) as exc:
                skip(group, type(exc).__name__)
        if pending:
            (group, name), (folder, r) = pending.popitem()
            frame = folder / "originals" / name
            try:
                if not frame.resolve().is_relative_to(folder.resolve()):
                    raise ValueError("unsafe")
                image = cv2.imread(str(frame))
                if image is None:
                    raise ValueError("unreadable")
                r["pred"] = w.classify(image, r["box"])
            except (ValueError, OSError, KeyError) as exc:
                skipped[group] = type(exc).__name__
        if time.monotonic() - last > 45:
            publish("Processing history")
            last = time.monotonic()
    publish("History scan finished")


if __name__ == "__main__":
    history()
