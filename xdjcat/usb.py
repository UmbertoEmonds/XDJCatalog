"""Lecture d'une clé USB exportée par rekordbox vers une entrée du catalogue."""
import os
from datetime import datetime

from .pdb import PDB, load


def read_usb(mount, uuid):
    """Lève une exception si la clé est illisible : l'appelant garde alors l'ancienne entrée."""
    pdb_path = os.path.join(mount, "PIONEER", "rekordbox", "export.pdb")
    tracks, playlists = load(PDB(pdb_path))
    in_playlist = {tid for p in playlists for _, tid in p["tracks"]}
    out_tracks = {}
    for tid, t in tracks.items():
        row = {k: t.get(k, "") for k in ("title", "artist", "album", "label", "genre", "comment", "key")}
        row.update(duration=t.get("duration", 0), bpm=t.get("bpm", 0),
                   bpm_src="rekordbox", key_src="rekordbox", key_doubt=False)
        out_tracks[str(tid)] = row
    return {
        "uuid": uuid,
        "name": os.path.basename(os.path.normpath(mount)),
        "read_at": datetime.now().isoformat(timespec="seconds"),
        "playlists": [{"path": p["path"], "tracks": [[pos, str(tid)] for pos, tid in p["tracks"]]} for p in playlists],
        "loose": sorted(tid for tid in tracks if tid not in in_playlist),
        "tracks": out_tracks,
    }
