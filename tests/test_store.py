from xdjcat.store import Catalog


def make(tmp_path):
    return Catalog(tmp_path / "catalog.json")


def test_next_cd_number_fills_after_max(tmp_path):
    c = make(tmp_path)
    for n in (1, 2, 5):
        c.upsert_cd(f"mb:{n}", {"number": n, "tracks": []})
    assert c.next_cd_number() == 6


def test_next_cd_number_empty(tmp_path):
    assert make(tmp_path).next_cd_number() == 1


def test_override_survives_upsert(tmp_path):
    c = make(tmp_path)
    tracks = [{"n": i, "title": f"Piste {i:02d}"} for i in (1, 2, 3)]
    c.upsert_cd("mb:x", {"number": 1, "album": "A", "tracks": tracks})
    c.set_override("mb:x", {"album": "Homework", "tracks": {"3": {"title": "Da Funk"}}})
    c.upsert_cd("mb:x", {"number": 1, "album": "A", "tracks": [dict(t) for t in tracks]})
    cd = c.effective_cd("mb:x")
    assert cd["album"] == "Homework"
    assert cd["tracks"][2]["title"] == "Da Funk"
    assert cd["tracks"][0]["title"] == "Piste 01"


def test_save_and_reload(tmp_path):
    c = make(tmp_path)
    c.set_usb("U1", {"name": "UMBERTO", "playlists": [], "loose": [], "tracks": {}})
    c.save()
    assert Catalog(tmp_path / "catalog.json").data["usb"]["U1"]["name"] == "UMBERTO"


def test_save_rotates_backups(tmp_path):
    c = make(tmp_path)
    for i in range(7):
        c.upsert_cd(f"mb:{i}", {"number": i + 1, "tracks": []})
        c.save()
    for i in range(1, 6):
        assert (tmp_path / f"catalog.json.{i}").exists()
    assert not (tmp_path / "catalog.json.6").exists()


def test_remove(tmp_path):
    c = make(tmp_path)
    c.upsert_cd("mb:x", {"number": 1, "tracks": []})
    c.set_override("mb:x", {"album": "X"})
    c.remove("cd", "mb:x")
    assert "mb:x" not in c.data["cds"] and "mb:x" not in c.data["overrides"]
