"""CD de données : empreinte et liste des fichiers lisibles par le XDJ-R1."""
import hashlib
import os
from pathlib import Path

# Le XDJ-R1 ne lit pas l'AAC sur CD-ROM
PLAYABLE = {".mp3", ".wav", ".aif", ".aiff"}


def _files(mount):
    root = Path(mount)
    out = []
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for f in files:
            if not f.startswith(".") and os.path.splitext(f)[1].lower() in PLAYABLE:
                out.append(Path(dirpath, f).relative_to(root))
    return sorted(out, key=lambda p: str(p).lower())


def fingerprint(mount):
    root = Path(mount)
    h = hashlib.sha1()
    for rel in _files(mount):
        h.update(f"{rel.as_posix()}|{(root / rel).stat().st_size}\n".encode())
    return "data:" + h.hexdigest()[:20]


def _tags(path):
    try:
        import mutagen
        f = mutagen.File(path, easy=True)
    except Exception:
        return {}, 0
    if f is None:
        return {}, 0
    tags = f.tags or {}
    first = lambda k: (tags.get(k) or [""])[0]
    return {"title": first("title"), "artist": first("artist"), "album": first("album")}, int(getattr(f.info, "length", 0) or 0)


def read_data_cd(mount, read_tags=True):
    """Pistes dans l'ordre supposé du XDJ (chemin, alphabétique) — ordre non vérifié sur la platine."""
    tracks = []
    for n, rel in enumerate(_files(mount), 1):
        meta, length = _tags(Path(mount) / rel) if read_tags else ({}, 0)
        tracks.append({
            "n": n, "file": rel.as_posix(),
            "title": meta.get("title") or rel.stem, "artist": meta.get("artist", ""), "album": meta.get("album", ""),
            "duration": length, "bpm": 0, "bpm_src": "", "key": "", "key_src": "", "key_doubt": False,
        })
    return tracks
