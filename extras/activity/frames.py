"""Resolve only indexed, visible frames in completed recorder events."""

import json
import re
import sqlite3
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from threading import Lock


def visible(state, key):
    hidden = state / "hidden-groups.json"
    if hidden.exists() and key.split("/")[0] in json.loads(hidden.read_text()):
        return False
    db = state / "selections.sqlite3"
    if db.exists():
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as con:
            if con.execute("select 1 from no_bird where id=?", (key,)).fetchone():
                return False
    return True


def roots(state):
    from settings import BASE

    config = BASE / "history-sources.json"
    sources = json.loads(config.read_text()) if config.exists() else {}
    queue = state / "review-queue.json"
    entries = json.loads(queue.read_text())["additional_roots"] if queue.exists() else []
    return [
        Path(e["path"]) for e in reversed(entries) if Path(e["path"]).name == "candidate-groups"
    ] + [Path(p) for p in sources.get("archives", [])]


def locate(key, row, capture, archives):
    if not re.fullmatch(r"[a-f0-9]{32}/[0-9]+[.]jpg", key):
        return None
    group, name = key.split("/")
    day = datetime.fromtimestamp(row["t"], timezone.utc).date().isoformat()
    from settings import BASE

    config = BASE / "history-sources.json"
    extra = json.loads(config.read_text()).get("captures", []) if config.exists() else []
    for root in [*archives, capture / day, *(Path(p) / day for p in extra)]:
        folder = root / group
        if not folder.exists():
            continue
        meta = folder / "event.json"
        if root.is_symlink() or folder.is_symlink() or meta.is_symlink():
            return None
        if not meta.is_file():
            continue
        data = json.loads(meta.read_text())
        if data.get("owner_deleted") or not data.get("complete") or data.get("event_id") != group:
            return None
        frame = folder / "originals" / name
        if frame.is_symlink() or frame.parent.is_symlink():
            return None
        if frame.is_file() and any(f["path"] == "originals/" + name for f in data["frames"]):
            return frame
    return None


@lru_cache(maxsize=64)
def preview(path, mtime):
    import io

    from PIL import Image

    buf = io.BytesIO()
    with Image.open(path) as im:
        im.draft("RGB", (640, 360))
        im.thumbnail((640, 480))
        im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


lock = Lock()


@lru_cache(maxsize=2)
def _snapshot(path, version):
    return json.loads(path.read_text())


def snapshot(path):
    try:
        stat = path.stat()
        return _snapshot(path, (stat.st_ino, stat.st_mtime_ns))
    except FileNotFoundError:
        return {}


def image(path, base, state, capture):
    match = re.fullmatch(r"/visit-(photo|thumb)/([a-f0-9]{32})/([0-9]+[.]jpg)", path)
    if not match:
        return None
    mode, group, name = match.groups()
    key = group + "/" + name
    try:
        if not visible(state, key):
            return None
        scores = snapshot(base / "scores.json")
        rows = scores.get(group)
        if rows is None:
            rows = snapshot(base / "history.json").get("scores", {}).get(group, [])
        row = next((r for r in rows if r["file"] == name), None)
        if not row:
            return None
        p = locate(key, row, capture, roots(state))
        if p is None:
            return None
        if mode == "photo":
            return p.read_bytes()
        with lock:
            return preview(p, p.stat().st_mtime_ns)
    except (ValueError, KeyError, OSError, sqlite3.Error):
        return None
