import activity as a
from region import samples


def event(t, name="Carolina Wren", score=0.91):
    return [
        {"t": t + i, "file": str(i) + ".jpg", "score": 0.84, "pred": [[name, score]]}
        for i in range(2)
    ]


def test_evidence():
    names = {"Carolina Wren"}
    assert a.identify(event(0), names) == "Carolina Wren"
    assert a.identify(event(0)[:1], names) == "Unknown"
    assert a.identify(event(0, score=0.68), names) == "Unknown"
    assert a.identify(event(0, "Eurasian Wren"), names) == "Unknown"
    assert a.identify(event(0)[:1] + event(1, "Other")[1:], names) == "Unknown"
    assert a.identify(
        event(0, "Carolina Chickadee")[:1] + event(1, "Black-capped Chickadee")[1:],
        names,
    ).startswith("Chickadee ·")


def test_grouping_and_exclusions():
    groups = {
        "a": event(36000),
        "b": event(36031, "Blue Jay"),
        "c": event(36063),
        "d": event(36100),
    }
    days = a.visits(groups, {"d"}, {"c/0.jpg"}, {"Carolina Wren", "Blue Jay"})
    rows = list(days.values())[0]
    assert [x["names"] for x in rows] == [{"Blue Jay", "Carolina Wren"}, {"Unknown"}]
    assert rows[0]["end"] == 36032


def test_sampling():
    assert samples([]) == []
    assert samples([1]) == [1]
    chosen = samples(list(range(500)))
    assert chosen[0] == 0 and chosen[-1] == 499 and len(chosen) == len(set(chosen)) == 9


def test_dashboard(tmp_path, monkeypatch):
    import json

    for name in ["BASE", "STATE", "CAPTURE"]:
        monkeypatch.setattr(a, name, tmp_path)
    (tmp_path / "scores.json").write_text(
        json.dumps({"a": event(36000), "b": event(37000, "Blue Jay")})
    )
    (tmp_path / "species.txt").write_text("Carolina Wren\nBlue Jay")
    day = a.local(36000).date().isoformat()
    page = a.render("day=" + day + "&bird=Blue+Jay")
    assert (
        "Visits by hour · Blue Jay" in page
        and "Carolina Wren" not in page.split("Visit timeline")[-1]
    )
    assert "<script>" not in a.render("bird=<script>")


def test_visit_images(tmp_path, monkeypatch):
    import json
    import sqlite3

    import frames

    for name in ["BASE", "STATE", "CAPTURE"]:
        monkeypatch.setattr(a, name, tmp_path)
    g = "a" * 32
    folder = tmp_path / "1970-01-01" / g
    (folder / "originals").mkdir(parents=True)
    (folder / "event.json").write_text(
        json.dumps(dict(complete=True, event_id=g, frames=[{"path": "originals/0.jpg"}]))
    )
    (folder / "originals" / "0.jpg").write_bytes(b"original")
    (tmp_path / "scores.json").write_text(json.dumps({g: event(36000)}))
    (tmp_path / "species.txt").write_text("Carolina Wren")
    url = "/visit-photo/" + g + "/0.jpg"

    def get(path):
        return frames.image(path, tmp_path, tmp_path, tmp_path)

    for mode in (False, True):
        page = a.render("day=" + a.local(36000).date().isoformat() + "&bird=Carolina+Wren", mode)
        assert url in page and "Original no longer" not in page
    assert get(url) == b"original"
    assert get(url.replace("0.jpg", "../event.json")) is None
    assert get(url.replace("0.jpg", "1.jpg")) is None
    (tmp_path / "hidden-groups.json").write_text(json.dumps([g]))
    assert get(url) is None
    (tmp_path / "hidden-groups.json").write_text("[]")
    with sqlite3.connect(tmp_path / "selections.sqlite3") as con:
        con.execute("create table no_bird (id text)")
        con.execute("insert into no_bird values (?)", (g + "/0.jpg",))
    assert get(url) is None


def test_history_union(tmp_path, monkeypatch):
    import json

    for name in ["BASE", "STATE", "CAPTURE"]:
        monkeypatch.setattr(a, name, tmp_path)
    data = dict(
        days=[a.local(36000).date().isoformat()],
        scores={"past": event(36000), "duplicate": event(37000)},
        status="Scanning",
        remaining=3,
        crops=2,
    )
    (tmp_path / "history.json").write_text(json.dumps(data))
    (tmp_path / "scores.json").write_text(json.dumps({"duplicate": event(130000)}))
    page = a.render("day=all")
    assert (
        "<strong>2</strong>Estimated visits" in page
        and "Daily history" in page
        and "Scanning" in page
    )
    assert "Original no longer available" in a.render("day=" + data["days"][0])
