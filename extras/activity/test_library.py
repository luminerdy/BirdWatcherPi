import io
import json
import zipfile
from datetime import datetime

import pytest

import library as lib


def test_season_boundary():
    assert lib.season(datetime(2026, 12, 31)) == lib.season(datetime(2027, 1, 1))
    assert lib.season(datetime(2026, 11, 30)) != lib.season(datetime(2026, 12, 1))


def test_private_album(tmp_path, monkeypatch):
    monkeypatch.setattr(lib, "BASE", tmp_path)
    key = "a" * 32 + "/42.jpg"
    monkeypatch.setattr(
        lib.frames, "image", lambda path, *args: b"jpeg" if path == "/visit-photo/" + key else None
    )
    lib.favorite_request(json.dumps({"key": key, "save": True}))
    lib.update(key, True)
    assert lib.favorites() == [key]
    with zipfile.ZipFile(io.BytesIO(lib.album(""))) as archive:
        assert archive.read(key.replace("/", "-")) == b"jpeg"
    with pytest.raises(ValueError):
        lib.update("bad", True)
    lib.update(key, False)
    assert not lib.favorites()


def test_portraits(tmp_path, monkeypatch):
    monkeypatch.setattr(lib, "BASE", tmp_path)
    (tmp_path / "portraits.json").write_text('{"a":2,"b":6,"c":9}')
    row = {"pred": [["Blue Jay", 0.91]], "t": 10, "score": 0.9}
    visits = [
        {"photos": {"Blue Jay": [("a", row), ("b", row)]}},
        {"photos": {"Blue Jay": [("c", row)]}},
    ]
    assert [p[2] for p in lib.shortlist(visits, "Blue Jay")] == ["c", "b"]
