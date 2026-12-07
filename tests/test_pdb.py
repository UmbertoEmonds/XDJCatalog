import os

import pytest

from xdjcat.pdb import PDB, load

USB = "/Volumes/UMBERTO"
PDB_PATH = os.path.join(USB, "PIONEER", "rekordbox", "export.pdb")


@pytest.mark.skipif(not os.path.isfile(PDB_PATH), reason="clé UMBERTO non branchée")
def test_pdb_reads_usb_fixture():
    tracks, playlists = load(PDB(PDB_PATH))
    test = next(p for p in playlists if p["path"] == ["test"])
    by_pos = {pos: tracks[tid] for pos, tid in test["tracks"]}
    assert by_pos[1]["title"].startswith("Milky")
    assert "RIGHTEOUS GROOVE" in by_pos[10]["title"]
    assert by_pos[19]["title"] == "Atm Jam (Kaytranada Remix)"
    assert by_pos[19]["duration"] == 244
