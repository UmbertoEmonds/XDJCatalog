from unittest import mock

from xdjcat import usb, volumes


def test_classify(tmp_path):
    rb = tmp_path / "rb"
    (rb / "PIONEER" / "rekordbox").mkdir(parents=True)
    (rb / "PIONEER" / "rekordbox" / "export.pdb").write_bytes(b"x")
    cd = tmp_path / "cd"
    cd.mkdir()
    (cd / ".TOC.plist").write_text("x")
    data = tmp_path / "data"
    data.mkdir()
    (data / "a.mp3").write_bytes(b"x")
    other = tmp_path / "other"
    other.mkdir()
    with mock.patch.object(volumes, "volume_info", return_value={"uuid": "u", "optical": True}):
        assert volumes.classify(str(rb)) == "usb_rekordbox"
        assert volumes.classify(str(cd)) == "cd_audio"
        assert volumes.classify(str(data)) == "cd_data"
        assert volumes.classify(str(other)) is None
    with mock.patch.object(volumes, "volume_info", return_value={"uuid": "u", "optical": False}):
        assert volumes.classify(str(data)) is None


def test_loose_tracks_listed():
    tracks = {1: {"id": 1, "title": "A"}, 2: {"id": 2, "title": "B"}, 3: {"id": 3, "title": "C"}}
    playlists = [{"path": ["test"], "tracks": [[1, 1], [2, 3]]}]
    with mock.patch.object(usb, "load", return_value=(tracks, playlists)), \
            mock.patch.object(usb, "PDB"), mock.patch("os.path.isfile", return_value=True):
        entry = usb.read_usb("/Volumes/K", "U1")
    assert entry["name"] == "K"
    assert entry["loose"] == [2]
    assert entry["tracks"]["1"]["bpm_src"] == "rekordbox"
    assert entry["playlists"][0]["tracks"] == [[1, "1"], [2, "3"]]
