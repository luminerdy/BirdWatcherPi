"""Species history, visit trends and private favorite albums."""

import io
import json
import sqlite3
import time
import zipfile
from collections import Counter, defaultdict
from datetime import timedelta
from html import escape
from urllib.parse import parse_qs, urlencode

import frames
from activity import index, local, stamp
from settings import BASE, CAPTURE, STATE


def catalog(days):
    birds = defaultdict(list)
    for day in sorted(days):
        for visit in days[day]:
            for name in visit["names"]:
                if name != "Unknown" and "uncertain" not in name:
                    birds[name].append(visit)
    return birds


def season(t):
    start = ((t.month % 12) // 3) * 3
    return f"{t.year + (t.month == 12)} {('Winter', 'Spring', 'Summer', 'Fall')[start // 3]}"


def trends(visits):
    times = [local(v["start"]) for v in visits]
    grid = Counter((d.weekday(), d.hour) for d in times)
    peak = max(grid.values(), default=1)
    hours = range(
        min((t.hour for t in times), default=6), max((t.hour for t in times), default=18) + 1
    )
    html = (
        '<section><h2>Visits by weekday and hour</h2><div class="scroll"><table><tr><th></th>'
        + "".join(f"<th>{h % 12 or 12}{'a' if h < 12 else 'p'}</th>" for h in hours)
        + "</tr>"
    )
    for weekday, label in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
        html += f"<tr><th>{label}</th>"
        for h in hours:
            count = grid[weekday, h]
            html += f'<td style="background:rgba(16,99,74,{count / peak:.2f});color:{"white" if count / peak > 0.56 else "#153d31"}">{count or "·"}</td>'
        html += "</tr>"
    html += "</table></div><p>Local visit starts. A dot means no recorded starts. Coverage varies by day.</p></section>"
    html += '<div class="grid">'
    for title, fn in [
        ("Weeks starting Monday", lambda d: (d.date() - timedelta(days=d.weekday())).isoformat()),
        ("Months", lambda d: d.strftime("%Y-%m")),
        ("Seasons", season),
    ]:
        counts = Counter(fn(d) for d in times)
        html += f"<section><h2>{title}</h2>"
        for key, value in sorted(counts.items(), reverse=True):
            html += f'<div class="line"><span>{key}</span><meter min="0" max="{max(counts.values())}" value="{value}"></meter><b>{value}</b></div>'
        html += "</section>"
    return html + "</div>"


def favorites():
    path = BASE / "favorites.sqlite3"
    if not path.exists():
        return []
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        return [x[0] for x in db.execute("select photo from saved order by added desc")]


def update(key, save):
    if save and not frames.image("/visit-photo/" + key, BASE, STATE, CAPTURE):
        raise ValueError("unavailable")
    with sqlite3.connect(BASE / "favorites.sqlite3") as db:
        db.execute("create table if not exists saved(photo text primary key,added real)")
        if save:
            db.execute("insert or ignore into saved values(?,?)", (key, time.time()))
        else:
            db.execute("delete from saved where photo=?", (key,))


def shortlist(visits, name):
    ranked = frames.snapshot(BASE / "portraits.json")
    candidates = []
    for v in visits:
        possible = [
            (ranked.get(key, 0), r["score"], key, r["t"])
            for key, r in v["photos"][name]
            if r.get("pred") and r["pred"][0][0] == name
        ]
        if possible:
            candidates.append(max(possible))
    return sorted(candidates, reverse=True)


def available(items, limit=12):
    archives = frames.roots(STATE)
    live = frames.snapshot(BASE / "scores.json")
    history = frames.snapshot(BASE / "history.json").get("scores", {})
    result = []
    for item in items:
        key = item[2]
        group, name = key.split("/")
        row = next((r for r in live.get(group, history.get(group, [])) if r["file"] == name), None)
        try:
            if row and frames.locate(key, row, CAPTURE, archives):
                result.append(item)
                if len(result) == limit:
                    break
        except (ValueError, OSError, KeyError):
            continue
    return result


def album(query):
    params = parse_qs(query)
    name = params.get("bird", [""])[0]
    if name:
        birds = catalog(index()[0])
        keys = [x[2] for x in available(shortlist(birds.get(name, []), name))]
    else:
        start = int(params.get("start", ["0"])[0])
        if start < 0:
            raise ValueError()
        keys = favorites()[start : start + 20]
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
        for key in keys:
            data = frames.image("/visit-photo/" + key, BASE, STATE, CAPTURE)
            if data:
                archive.writestr(key.replace("/", "-"), data)
        if not archive.namelist():
            raise ValueError("no available photos")
    return output.getvalue()


def photo(key, label):
    return f'<a href="/visit-photo/{key}"><img loading="lazy" src="/visit-thumb/{key}" alt="{escape(label)}"></a>'


def button(key, saved):
    return f'<button data-key="{key}" aria-pressed="{str(key in saved).lower()}">{"★ Saved" if key in saved else "☆ Favorite"}</button>'


SCRIPT = """<script>
document.addEventListener("click",async e=>{
 const btn=e.target.closest("button[data-key]");if(!btn)return;
 const save=btn.getAttribute("aria-pressed")!=="true";btn.disabled=true;
 try{const res=await fetch("/favorite",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key:btn.dataset.key,save})});
 if(!res.ok)throw Error();btn.setAttribute("aria-pressed",String(save));btn.textContent=save?"★ Saved":"☆ Favorite";
 if(location.pathname==="/favorites"&&!save)location.reload()}
 catch{btn.textContent="Could not save · retry"}finally{btn.disabled=false}
})</script>"""

STYLE = """<style>
*{box-sizing:border-box}body{margin:auto;max-width:1200px;padding:3vw;background:#f5f5ef;color:#173e34;font:16px/1.5 system-ui}a{color:#165841}nav,.tools{display:flex;gap:12px;align-items:center;flex-wrap:wrap}nav{padding:15px 0;border-bottom:1px solid #c6d2ca}nav b{margin-right:auto;letter-spacing:.14em;font-size:13px}h1,h2{font:normal 30px Georgia;margin:10px 0}h1{font-size:clamp(34px,5vw,62px);margin-top:28px}p{color:#52685f}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px}section,article{min-width:0;background:white;padding:18px;border-radius:15px;margin:8px 0}img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px}button,.pill{display:inline-block;color:#fff;background:#15513e;font:inherit;border:0;padding:8px 14px;border-radius:22px;cursor:pointer;text-decoration:none}button[aria-pressed=true]{background:#f3dec0;color:#543c19}.scroll{overflow:auto}table{border-spacing:3px;width:100%;font-size:14px}th,td{text-align:center;padding:7px;border-radius:4px}.line{display:grid;grid-template-columns:100px 1fr 40px;align-items:center;gap:9px}meter{width:100%}small{color:#6a5032}article p{margin:5px 0 12px}article h2{font-size:25px}
</style>"""


def render(path, query):
    days, _, _ = index()
    birds = catalog(days)
    saved = favorites()
    name = parse_qs(query).get("bird", [""])[0]
    title = "Favorites" if path == "/favorites" else name if name in birds else "Species library"
    out = f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · BirdWatcher</title>{STYLE}<nav><b>BIRDWATCHER</b><a href="/activity">Activity</a><a href="/gallery">Visit photos</a><a href="/species">Species</a><a href="/favorites">Favorites</a></nav><h1>{escape(title)}</h1>'
    if path == "/favorites":
        out += '<p>Favorites bookmark originals on this Pi. Download a copy before older photos expire.</p><div class="tools">'
        for i in range(0, len(saved), 20):
            out += f'<a class="pill" href="/album.zip?start={i}">Download {i + 1}–{min(i + 20, len(saved))} (ZIP)</a>'
        out += '</div><div class="grid">'
        for key in saved:
            if frames.visible(STATE, key):
                content = (
                    photo(key, "Favorite")
                    if available([(0, 0, key, 0)])
                    else "<p>Original unavailable</p>"
                )
                out += "<article>" + content + button(key, saved) + "</article>"
        if not saved:
            out += "<p>Choose ☆ Favorite under a visit photo to save it here.</p>"
        return out + "</div>" + SCRIPT + "</html>"
    if name in birds:
        visits = birds[name]
        q = urlencode({"bird": name})
        out += f"<p>{len(visits)} estimated visits · First {local(visits[0]['start']):%b %d, %Y %I:%M %p} · Latest {local(visits[-1]['start']):%b %d, %Y %I:%M %p}</p>"
        out += f'<div class="tools"><a href="/gallery?day=all&amp;{q}#photos">All visit dates</a><a class="pill" href="/album.zip?{q}">Download highlights (ZIP)</a></div><h2>Highlights</h2><div class="grid">'
        for _, _, key, t in available(shortlist(visits, name)):
            out += (
                "<article>"
                + photo(key, name)
                + f"<p>{local(t):%a, %b %d} · {stamp(t)}</p>"
                + button(key, saved)
                + "</article>"
            )
        out += "</div>"
    else:
        visits = [v for d in sorted(days) for v in days[d]]
        out += f'<p>{len(birds)} likely species · {len(visits)} estimated visits including unknowns. Choose a bird for photos and activity.</p><div class="grid">'
        for species, group in sorted(birds.items(), key=lambda pair: -len(pair[1])):
            q = urlencode({"bird": species})
            picks = available(shortlist(group, species), 1)
            cover = (
                f'<img loading="lazy" src="/visit-thumb/{picks[0][2]}" alt="{escape(species)}">'
                if picks
                else ""
            )
            hour = Counter(local(v["start"]).hour for v in group).most_common(1)[0][0]
            out += f'<article><a href="/species?{q}">{cover}<h2>{escape(species)}</h2></a><p>{len(group)} visits · Most starts around {hour % 12 or 12} {"AM" if hour < 12 else "PM"}<br>{local(group[0]["start"]):%b %d} – {local(group[-1]["start"]):%b %d}</p>'
            if 0 <= (local(time.time()).date() - local(group[0]["start"]).date()).days < 7:
                out += "<small>New this week</small> "
            if len(group) < 5:
                out += "<small>Few sightings · identification tentative</small>"
            out += "</article>"
        out += "</div><h2>All feeder activity</h2>"
    return (
        out
        + trends(visits)
        + "<p>Species names are estimates. Counts reflect visits, not individual birds or verified feeding.</p>"
        + SCRIPT
        + "</html>"
    )


def favorite_request(data):
    obj = json.loads(data)
    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("key"), str)
        or type(obj.get("save")) is not bool
    ):
        raise ValueError("invalid favorite")
    update(obj["key"], obj["save"])
