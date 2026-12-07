from xdjcat import rekordbox as rb

LIB = [
    {"path": "/m/a.mp3", "title": "A", "artist": "x", "duration": 200, "bpm": 128.0, "key": "8A"},
    {"path": "/m/b.mp3", "title": "B", "artist": "x", "duration": 300, "bpm": 124.0, "key": "5B"},
    {"path": "/m/c.mp3", "title": "C", "artist": "x", "duration": 301, "bpm": 122.0, "key": "4A"},
]


def test_match_unique_duration():
    assert rb.match_by_durations(LIB, [201]) == [LIB[0]]


def test_match_ambiguous_returns_none():
    assert rb.match_by_durations(LIB, [300, 500]) == [None, None]


def test_match_by_path():
    assert rb.match_by_path(LIB, ["/m/b.mp3", "/m/z.mp3"]) == {"/m/b.mp3": LIB[1]}


def test_load_library_returns_empty_on_failure(monkeypatch):
    def boom():
        raise RuntimeError("locked")
    monkeypatch.setattr(rb, "_open_db", boom)
    monkeypatch.setattr(rb, "RETRY_DELAY", 0)
    assert rb.load_library() == []
