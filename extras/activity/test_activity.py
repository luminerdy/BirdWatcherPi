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
