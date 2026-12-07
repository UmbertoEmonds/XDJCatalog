from unittest import mock

import pytest

from xdjcat import engine as eng
from xdjcat.store import Catalog

TOC = {"first": 1, "last": 2, "leadout": 150 + 75 * 500, "offsets": [150, 150 + 75 * 200]}
LIB = [
    {"path": "/m/a.mp3", "title": "A", "artist": "X", "duration": 200, "bpm": 128.0, "key": "8A"},
    {"path": "/m/b.mp3", "title": "B", "artist": "Y", "duration": 300, "bpm": 124.0, "key": "5B"},
]


@pytest.fixture
def env(tmp_path):
    events = []
    cat = Catalog(tmp_path / "catalog.json")
    e = eng.Engine(cat, events.append, rips_dir=tmp_path / "rips", data_dir=tmp_path / "data")
    patches = [
        mock.patch.object(eng.cd_audio, "read_toc", return_value=TOC),
        mock.patch.object(eng.cd_audio, "disc_id", return_value="DISC"),
        mock.patch.object(eng.cd_audio, "lookup_musicbrainz", return_value=[]),
        mock.patch.object(eng.cd_audio, "read_cdtext", return_value=None),
        mock.patch.object(eng.cd_audio, "write_tags"),
        mock.patch.object(eng.analysis, "analyze", return_value={"bpm": 120, "key": "1A", "key_doubt": True}),
    ]
    for p in patches:
        p.start()
    yield e, cat, events, tmp_path
    mock.patch.stopall()


def fake_rip(mount, dest, on_progress):
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for n in (1, 2):
        p = dest / ("%02d.aiff" % n)
        p.write_bytes(b"x")
        out.append(p)
    return out


def test_full_rekordbox_match_skips_rip(env):
    e, cat, events, _ = env
    with mock.patch.object(eng.rekordbox, "load_library", return_value=LIB), \
            mock.patch.object(eng.cd_audio, "rip", side_effect=AssertionError("ne doit pas ripper")):
        e.handle_cd_audio("/Volumes/Audio CD")
    cd = cat.effective_cd("mb:DISC")
    assert cd["number"] == 1 and cd["status"] == "done"
    assert [(t["title"], t["bpm"], t["bpm_src"]) for t in cd["tracks"]] == [("A", 128.0, "rekordbox"), ("B", 124.0, "rekordbox")]


def test_partial_match_rips_and_analyzes_unmatched(env):
    e, cat, events, tmp = env
    with mock.patch.object(eng.rekordbox, "load_library", return_value=LIB[:1]), \
            mock.patch.object(eng.cd_audio, "rip", side_effect=fake_rip):
        e.handle_cd_audio("/Volumes/Audio CD")
    cd = cat.effective_cd("mb:DISC")
    assert cd["rip_dir"] == str(tmp / "rips" / "CD-001")
    t1, t2 = cd["tracks"]
    assert (t1["bpm_src"], t2["bpm_src"]) == ("rekordbox", "essentia")
    assert t2["title"] == "Piste 02" and t2["key_doubt"] is True
    assert t2["file"].endswith("CD-001/02.aiff")


def test_known_cd_not_reripped(env):
    e, cat, events, _ = env
    cat.upsert_cd("mb:DISC", {"number": 7, "status": "done", "tracks": []})
    with mock.patch.object(eng.cd_audio, "rip", side_effect=AssertionError("re-rip")):
        e.handle_cd_audio("/Volumes/Audio CD")
    assert any(ev["type"] == "cd_known" for ev in events)


def test_sync_rekordbox_confirms_and_locks(env):
    e, cat, events, tmp = env
    f = str(tmp / "rips" / "CD-001" / "02.aiff")
    cat.upsert_cd("mb:DISC", {"number": 1, "status": "done", "rip_dir": str(tmp / "rips" / "CD-001"), "locked": False,
                              "tracks": [{"n": 2, "title": "x", "file": f, "bpm": 120, "bpm_src": "essentia", "key": "1A",
                                          "key_src": "essentia", "key_doubt": True}]})
    with mock.patch.object(eng.rekordbox, "load_library",
                           return_value=[{"path": f, "title": "x", "artist": "", "duration": 200, "bpm": 121.5, "key": "2A"}]):
        assert e.sync_rekordbox() is True
    cd = cat.cd("mb:DISC")
    assert cd["locked"] is True
    assert cd["tracks"][0]["bpm"] == 121.5 and cd["tracks"][0]["bpm_src"] == "rekordbox" and cd["tracks"][0]["key_doubt"] is False


def test_renumber_refused_when_locked(env):
    e, cat, _, _ = env
    cat.upsert_cd("mb:DISC", {"number": 1, "locked": True, "tracks": []})
    with pytest.raises(ValueError):
        e.renumber_cd("mb:DISC", 5)


def test_renumber_moves_rip_dir(env):
    e, cat, _, tmp = env
    d = tmp / "rips" / "CD-001"
    d.mkdir(parents=True)
    (d / "01.aiff").write_bytes(b"x")
    cat.upsert_cd("mb:DISC", {"number": 1, "locked": False, "rip_dir": str(d),
                              "tracks": [{"n": 1, "file": str(d / "01.aiff")}]})
    e.renumber_cd("mb:DISC", 5)
    cd = cat.cd("mb:DISC")
    assert cd["number"] == 5 and cd["rip_dir"].endswith("CD-005")
    assert (tmp / "rips" / "CD-005" / "01.aiff").exists() and cd["tracks"][0]["file"].endswith("CD-005/01.aiff")


def test_renumber_refuses_taken_number(env):
    e, cat, _, _ = env
    cat.upsert_cd("mb:A", {"number": 1, "tracks": []})
    cat.upsert_cd("mb:B", {"number": 2, "tracks": []})
    with pytest.raises(ValueError):
        e.renumber_cd("mb:B", 1)


def test_publish_debounced(env):
    e, _, _, _ = env
    with mock.patch.object(eng.time, "time", return_value=1000.0):
        e.publish_soon()
        first = e._publish_due
        e.publish_soon()
    assert e._publish_due == first == 1000.0 + eng.PUBLISH_DELAY


def test_usb_read_error_emits_event_and_keeps_previous(env):
    e, cat, events, _ = env
    cat.set_usb("U1", {"name": "K", "tracks": {"1": {}}, "playlists": [], "loose": []})
    with mock.patch.object(eng.volumes, "volume_info", return_value={"uuid": "U1", "optical": False}), \
            mock.patch.object(eng.usb, "read_usb", side_effect=ValueError("tronqué")):
        e.handle_usb("/Volumes/K")
    assert cat.data["usb"]["U1"]["tracks"] == {"1": {}}
    assert events[-1]["type"] == "error"


def test_publish_without_token_reports(env):
    e, _, events, _ = env
    with mock.patch.object(eng.publish, "get_token", return_value=None):
        e.do_publish()
    assert "jeton" in e.state["publish_error"].lower()
