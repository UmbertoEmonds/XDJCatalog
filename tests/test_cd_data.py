from xdjcat import cd_data


def disc(tmp_path, files):
    root = tmp_path / "DISC"
    for rel, size in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
    return root


def test_fingerprint_stable_order(tmp_path):
    a = disc(tmp_path / "a", {"b.mp3": 3, "dir/a.mp3": 5})
    b = disc(tmp_path / "b", {"dir/a.mp3": 5, "b.mp3": 3})
    assert cd_data.fingerprint(a) == cd_data.fingerprint(b)
    assert cd_data.fingerprint(a).startswith("data:")
    c = disc(tmp_path / "c", {"b.mp3": 4, "dir/a.mp3": 5})
    assert cd_data.fingerprint(c) != cd_data.fingerprint(a)


def test_aac_excluded_and_numbered(tmp_path):
    root = disc(tmp_path, {"02 b.mp3": 1, "01 a.wav": 1, "x.m4a": 1, "notes.txt": 1, "c.aiff": 1})
    tracks = cd_data.read_data_cd(root, read_tags=False)
    assert [t["file"] for t in tracks] == ["01 a.wav", "02 b.mp3", "c.aiff"]
    assert [t["n"] for t in tracks] == [1, 2, 3]
    assert tracks[0]["title"] == "01 a"
