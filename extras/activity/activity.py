"""Read-only presentation of locally indexed feeder events. No model imports."""

import json
import sqlite3
import time
import urllib.parse
from collections import Counter
from datetime import datetime
from html import escape

import frames
from settings import BASE, CAPTURE, STATE, ZONE


def load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def local(t):
    return datetime.fromtimestamp(t, ZONE)


def stamp(t):
    return local(t).strftime("%-I:%M %p")


def identify(rows, allowed):
    votes = [r["pred"][0] for r in rows if r.get("pred") and r["score"] >= 0.5]
    strong = Counter(name for name, s in votes if s >= 0.70)
    if len(strong) == 1 and max(strong.values()) >= 2:
        winner = next(iter(strong))
        if winner in allowed:
            return winner
    if len(votes) >= 2 and all(name.endswith("Chickadee") and s >= 0.45 for name, s in votes):
        return "Chickadee · species uncertain"
    return "Unknown"


def visits(scores, hidden, excluded, allowed):
    out = {}
    events = []
    for group, rows in scores.items():
        if group in hidden:
            continue
        rows = [r for r in rows if group + "/" + r["file"] not in excluded]
        if not rows or (len(rows) == 1 and rows[0]["score"] < 0.60):
            continue
        events.append(
            (
                min(r["t"] for r in rows),
                max(r["t"] for r in rows),
                identify(rows, allowed),
                [(group + "/" + r["file"], r) for r in rows],
            )
        )
    for start, end, name, images in sorted(events, key=lambda v: v[0]):
        day = local(start).date().isoformat()
        current = out.setdefault(day, [])
        if current and start - current[-1]["end"] <= 30:
            current[-1]["end"] = max(end, current[-1]["end"])
            current[-1]["names"].add(name)
        else:
            current.append(dict(start=start, end=end, names={name}, photos={}))
        current[-1]["photos"].setdefault(name, []).extend(images)
    return out


def photos(subset, choice):
    import library

    saved = library.favorites()
    archives = frames.roots(STATE)
    cards = []
    for visit in reversed(subset):
        for name in [choice] if choice else sorted(visit["names"] - {"Unknown"}) or ["Unknown"]:
            candidates = visit["photos"][name]
            links = []
            for key, row in sorted(
                candidates, key=lambda x: (bool(x[1].get("pred")), x[1]["score"]), reverse=True
            ):
                try:
                    if not frames.locate(key, row, CAPTURE, archives):
                        continue
                except (ValueError, OSError, KeyError):
                    continue
                links.append(key)
            title = f"{escape(name)} · {stamp(visit['start'])}"
            if not links:
                cards.append(
                    f"<article><b>{title}</b><p>Original no longer available</p></article>"
                )
                continue
            cover = links[0]
            more = "".join(
                f'<a href="/visit-photo/{k}">Frame {i}</a>' for i, k in enumerate(links, 1)
            )
            cards.append(
                f'<article><a href="/visit-photo/{cover}"><img loading="lazy" src="/visit-thumb/{cover}" alt="{title}"><b>{title}</b></a>{library.button(cover, saved)}<details><summary>All frames ({len(links)})</summary><nav>{more}</nav></details></article>'
            )
    return (
        '<div class="photos">' + "".join(cards) + "</div>"
        if cards
        else "<p>No indexed visits yet.</p>"
    )


def index():
    history = frames.snapshot(BASE / "history.json")
    scores = history.get("scores", {}) | frames.snapshot(BASE / "scores.json")
    progress = ""
    if history:
        progress = (
            escape(history["status"])
            + f" · {history['remaining']} events and {history['crops']} species crops pending"
        )

    hidden = set(load(STATE / "hidden-groups.json", []))
    excluded = set()
    if (STATE / "selections.sqlite3").exists():
        with sqlite3.connect((STATE / "selections.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
            excluded = {r[0] for r in db.execute("select id from no_bird")}
    allowed_path = BASE / "species.txt"
    allowed = set(allowed_path.read_text().splitlines()) if allowed_path.exists() else set()
    days = visits(scores, hidden, excluded, allowed)
    today = local(time.time()).date().isoformat()
    days.setdefault(today, [])
    for d in history.get("days", []):
        days.setdefault(d, [])
    for e in load(STATE / "review-queue.json", {}).get("additional_roots", []):
        prefix = e.get("date", "")[:10]
        try:
            datetime.strptime(prefix, "%Y-%m-%d")
        except ValueError:
            continue
        days.setdefault(prefix, [])

    gallery = load(STATE / "automatic.json", {})

    return days, progress, gallery


def render(query, gallery_mode=False, keepers=False):
    import library

    days, progress, gallery = index()
    today = local(time.time()).date().isoformat()
    params = urllib.parse.parse_qs(query)
    day = params.get("day", [today])[0]
    if day not in days and day != "all":
        day = today
    rows = days[day] if day != "all" else [v for d in sorted(days) for v in days[d]]
    groups = {}
    for row in rows:
        names = sorted(row["names"] - {"Unknown"}) or ["Unknown"]
        row["name"] = ", ".join(names)
        for name in names:
            groups.setdefault(name, []).append(row)
    choice = params.get("bird", [""])[0]
    if choice not in groups:
        choice = ""
    subset = groups[choice] if choice else rows
    counts = Counter(local(v["start"]).hour for v in subset)
    peak = max(counts.values(), default=1)
    bars = ""
    for h in range(24):
        label = str(h % 12 or 12) + ("a" if h < 12 else "p")
        n = counts[h]
        bars += f'<div title="{label} · {n} visits"><b>{n or ""}</b><i style="height:{round(n / peak * 95)}px"></i><small>{label if h % 2 == 0 else ""}</small></div>'

    def date_text(d):
        return datetime.fromisoformat(d).strftime("%a, %b %-d")

    def when(t):
        return local(t).strftime("%b %-d · %-I:%M %p") if day == "all" else stamp(t)

    params_day = ["all"] + sorted(days, reverse=True)
    options = "".join(
        f'<option value="{d}" {"selected" if d == day else ""}>{"All days" if d == "all" else date_text(d)}</option>'
        for d in params_day
    )
    nav = f'<a href="?day=all">All days</a><a href="?day={today}">Today</a><form method="get"><select aria-label="Choose day" name="day">{options}</select> <button>Go</button></form>'
    names = ""
    for name, items in sorted(
        groups.items(), key=lambda item: (item[0] == "Unknown", -len(item[1]))
    ):
        url = urllib.parse.urlencode(dict(day=day, bird=name))
        names += f'<tr><td><a href="?{url}#photos">{escape(name)}</a></td><td>{len(items)}</td><td>{when(items[0]["start"])}</td><td>{when(items[-1]["start"])}</td></tr>'
    health = load(CAPTURE / "health.json", {})
    camera = health.get("state", "unknown")
    if (
        camera == "capturing"
        and time.time() - datetime.fromisoformat(health["updated_utc"]).timestamp() > 90
    ):
        camera = "status stale"
    updated = (
        local((BASE / "scores.json").stat().st_mtime).strftime("%b %-d, %-I:%M %p")
        if (BASE / "scores.json").exists()
        else "pending"
    )
    gallery_link = (
        f'<a href="/activity?day={day}">Activity</a>'
        if gallery_mode
        else f'<a href="/gallery?day={day}">Visit photos</a>'
    )
    if keepers and gallery:
        latest = next(
            (d for d in sorted(gallery, reverse=True) if any(v.get("best") for v in gallery[d])),
            max(gallery),
        )
        gallery_link += f' <a href="/keepers?day={latest}">Best photos</a>'
    if day == "all":
        summary = []
        for d in sorted(days, reverse=True):
            matches = [v for v in days[d] if not choice or choice in v["names"]]
            if choice and not matches:
                continue
            url = urllib.parse.urlencode(dict(day=d, bird=choice))
            summary.append(
                f'<tr><td><a href="?{url}#photos">{date_text(d)}</a></td><td>{len(matches)}</td><td>{stamp(matches[0]["start"]) if matches else "—"}</td><td>{stamp(matches[-1]["start"]) if matches else "—"}</td></tr>'
            )
        photo_section = (
            "<table><tr><th>Open day</th><th>Visits</th><th>First</th><th>Last</th></tr>"
            + "".join(summary)
            + "</table>"
        )
    else:
        photo_section = photos(subset, choice)
    if gallery_mode:
        tabs = f'<a href="?day={day}">All birds</a>' + "".join(
            f'<a href="?{urllib.parse.urlencode(dict(day=day, bird=n))}">{escape(n)}</a>'
            for n in sorted(groups)
        )
        photo_section = "<nav>" + tabs + "</nav>" + photo_section
    photo_panel = f"""<section id="photos"><h2>{"Daily history" if day == "all" else "Visit timeline"} · {escape(choice or "All birds")}</h2><p>Select a date to see visits. Tap a photo to open the original. Visit photos include frames that did not pass the best-photo filter.</p>{photo_section}</section>
"""
    total = len(rows)
    named = sum(1 for n in groups if n != "Unknown" and "uncertain" not in n)
    return (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BirdWatcher · Activity</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:3vw;max-width:1060px;background:#f5f5ef;color:#143e34;font:16px/1.5 system-ui}a{color:#145846;text-underline-offset:3px}nav,header,.stats{display:flex;gap:12px;align-items:center;flex-wrap:wrap}header{justify-content:space-between;margin:12px 0 28px}header b{letter-spacing:.13em;font-size:13px}h1{font:clamp(36px,6vw,58px) Georgia;margin:10px 0}nav a,section,.stats div{background:white;border-radius:12px;padding:18px}nav a{padding:8px 14px;text-decoration:none}.on{background:#16483a;color:white}.stats div{flex:1;min-width:110px}.stats strong{font:32px Georgia;display:block}section,.stats,nav{margin:16px 0}h2{font:24px Georgia;margin:0 0 12px}p,small{color:#53675e}table{width:100%;border-collapse:collapse}td,th{text-align:right;padding:10px 3px;border-bottom:1px solid #dee7df}td:first-child,th:first-child{text-align:left}.plot{display:flex;align-items:end;height:146px}.plot div{flex:1;text-align:center;min-width:0;font-size:12px}.plot i{display:block;background:#20755a;margin:0 2px;border-radius:4px 4px 0 0}.plot small{display:block;height:18px;border-top:1px solid #9caf9e}ul{padding:0;columns:2;list-style:none}li{padding:5px 0;break-inside:avoid}time{display:inline-block;width:96px;color:#52635a}footer{font-size:14px}@media(max-width:570px){ul{columns:1}td,th{font-size:13px}section,.stats div{padding:12px}.plot small{font-size:9px}.stats strong{font-size:24px}}
.photos{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}.photos img{width:100%;aspect-ratio:16/9;display:block;border-radius:10px;margin-bottom:6px}summary{cursor:pointer}article{max-width:640px;overflow-wrap:anywhere}article nav a{background:#edf2ec} select,button{font:inherit;background:white;color:inherit;border:1px solid #b7cabc;border-radius:9px;padding:7px} button[data-key]{display:block;margin:8px 0;cursor:pointer}button[aria-pressed=true]{background:#f3dec0}</style>"""
        + f"""
<header><b>BIRDWATCHER</b>{gallery_link}<a href="/species">Species</a><a href="/favorites">Favorites</a><span>Camera · {escape(camera)}</span></header>
<h1>{"Visit photos" if gallery_mode else "Feeder activity"}</h1><nav>{nav}</nav>
<p>Time zone {escape(str(ZONE))} · Last index change {updated} · {progress} · Refresh for updates.</p>
<div class="stats"><div><strong>{total}</strong>Estimated visits</div><div><strong>{named}</strong>Likely species</div><div><strong>{when(rows[0]["start"]) if rows else "—"}</strong>First visit</div><div><strong>{when(rows[-1]["start"]) if rows else "—"}</strong>Last visit</div></div>
{photo_panel if gallery_mode else ""}
<section><h2>Visits by hour · {escape(choice or "All birds")}</h2>{f'<a href="?day={day}">Show all birds</a>' if choice else ""}<div class="plot">{bars}</div>
<small>Visit starts by local hour. Blank hours can include time without camera coverage.</small></section>
<section><h2>Likely visitors</h2><table><thead><tr><th>Filter by species</th><th>Visits</th><th>First</th><th>Last</th></tr></thead><tbody>{names}</tbody></table>
<p>Names require agreement in two frames of an event. A visit can count toward several species. Unknown includes weak or conflicting evidence.</p></section>
{"" if gallery_mode else photo_panel}
<footer>Detections within 30 seconds are grouped together. A visit can include several birds. These counts do not establish feeding or individual identity. Species estimates use <a href="https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K">BirdTrace FastViT-MA36</a> (CC BY-NC 4.0) on this Pi.</footer>{library.SCRIPT}</html>"""
    )
