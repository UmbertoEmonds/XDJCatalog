import json
import shutil
from pathlib import Path
from unittest import mock

from xdjcat import cd_audio

FIX = Path(__file__).parent / "fixtures"


def cd_volume(tmp_path):
    vol = tmp_path / "Audio CD"
    vol.mkdir()
    shutil.copy(FIX / "toc.plist", vol / ".TOC.plist")
    for n in (10, 2, 1):
        (vol / f"{n} Audio Track.aiff").write_bytes(b"audio%d" % n)
    return vol


def test_read_toc_fixture(tmp_path):
    toc = cd_audio.read_toc(cd_volume(tmp_path))
    assert toc == {"first": 1, "last": 6, "leadout": 95462,
                   "offsets": [150, 15363, 32314, 46592, 63414, 80489]}


def test_disc_id_known_vector():
    toc = {"first": 1, "last": 6, "leadout": 95462, "offsets": [150, 15363, 32314, 46592, 63414, 80489]}
    assert cd_audio.disc_id(toc) == "49HHV7Eb8UKF3aQiNmu1GR8vKTY-"


def test_durations_from_toc():
    toc = {"first": 1, "last": 2, "leadout": 150 + 75 * 300, "offsets": [150, 150 + 75 * 100]}
    assert cd_audio.durations(toc) == [100, 200]


def test_track_files_sorted(tmp_path):
    names = [p.name for p in cd_audio.track_files(cd_volume(tmp_path))]
    assert names == ["1 Audio Track.aiff", "2 Audio Track.aiff", "10 Audio Track.aiff"]


def test_rip_never_overwrites(tmp_path):
    vol = cd_volume(tmp_path)
    dest = tmp_path / "CD-001"
    dest.mkdir()
    (dest / "01.aiff").write_bytes(b"precious")
    out = cd_audio.rip(vol, dest, on_progress=lambda i, n: None)
    assert (dest / "01.aiff").read_bytes() == b"precious"
    assert (dest / "02.aiff").read_bytes() == b"audio2"
    assert [p.name for p in out] == ["01.aiff", "02.aiff", "10.aiff"]


def test_parse_musicbrainz_release():
    payload = {"releases": [{
        "title": "Homework", "date": "1997-01-20",
        "artist-credit": [{"name": "Daft Punk", "joinphrase": ""}],
        "label-info": [{"label": {"name": "Virgin"}}],
        "media": [{"discs": [{"id": "DISC"}], "tracks": [
            {"title": "Daftendirekt", "artist-credit": [{"name": "Daft Punk", "joinphrase": ""}]},
            {"title": "WDPK 83.7 FM", "artist-credit": [{"name": "Daft Punk", "joinphrase": ""}]}]}]}]}
    with mock.patch.object(cd_audio, "_http_json", return_value=payload):
        rel = cd_audio.lookup_musicbrainz("DISC")
    assert rel == [{"artist": "Daft Punk", "album": "Homework", "year": "1997", "label": "Virgin",
                    "tracks": [{"title": "Daftendirekt", "artist": "Daft Punk"},
                               {"title": "WDPK 83.7 FM", "artist": "Daft Punk"}]}]


def test_musicbrainz_offline_returns_empty():
    with mock.patch.object(cd_audio, "_http_json", side_effect=OSError("offline")):
        assert cd_audio.lookup_musicbrainz("DISC") == []


def test_parse_cdtext():
    out = """CD-TEXT for Disc:
\tTITLE: Mon mix
\tPERFORMER: Umberto
CD-TEXT for Track  1:
\tTITLE: Intro
\tPERFORMER: Alan Braxe
CD-TEXT for Track  2:
\tTITLE: Jazzy Things
"""
    assert cd_audio.parse_cdtext(out) == {
        "album": "Mon mix", "artist": "Umberto",
        "tracks": {1: {"title": "Intro", "artist": "Alan Braxe"}, 2: {"title": "Jazzy Things"}}}


def test_write_tags_roundtrip(tmp_path):
    import subprocess
    from mutagen.aiff import AIFF
    f = tmp_path / "01.aiff"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "1", str(f)], check=True)
    cd_audio.write_tags(f, {"title": "Été </script>", "artist": "Daft Punk", "album": "Homework", "n": 1, "cd": "CD-043"})
    tags = AIFF(f).tags
    assert str(tags["TIT2"]) == "Été </script>"
    assert str(tags["TRCK"]) == "1"
    assert "CD-043" in str(tags.getall("COMM")[0])
