"""Lecture seule de la bibliothèque rekordbox 6 (master.db) via pyrekordbox."""
import logging
import os
import time

DB_DIR = os.path.expanduser("~/Library/Pioneer/rekordbox")
RETRIES = 3
RETRY_DELAY = 2
log = logging.getLogger(__name__)


def _open_db():
    from pyrekordbox import Rekordbox6Database
    return Rekordbox6Database()


def load_library():
    """Liste des morceaux connus de rekordbox ; [] si la base est illisible (verrouillée, absente…)."""
    for attempt in range(RETRIES):
        try:
            db = _open_db()
            try:
                out = []
                for c in db.get_content():
                    if not c.FolderPath:
                        continue
                    out.append({
                        "path": c.FolderPath,
                        "title": c.Title or "",
                        "artist": c.ArtistName or "",
                        "duration": int(c.Length or 0),
                        # rekordbox stocke le BPM ×100 ; 0 = pas encore analysé
                        "bpm": round((c.BPM or 0) / 100, 2),
                        "key": c.Key.ScaleName if c.Key else "",
                    })
                return out
            finally:
                db.close()
        except Exception as e:  # base verrouillée ou en cours d'écriture par rekordbox
            log.warning("lecture master.db impossible (essai %d) : %s", attempt + 1, e)
            time.sleep(RETRY_DELAY)
    return []


def library_mtime():
    try:
        return os.path.getmtime(os.path.join(DB_DIR, "master.db"))
    except OSError:
        return 0.0


def match_by_path(lib, paths):
    index = {t["path"]: t for t in lib}
    return {p: index[p] for p in paths if p in index}


def match_by_durations(lib, durations, tolerance=1):
    """Pour chaque durée, le morceau unique de la bibliothèque à ±tolerance s, sinon None."""
    out = []
    for d in durations:
        # les échantillons du Sampler (quelques secondes) ne peuvent pas être des pistes de CD
        cands = [t for t in lib if t["duration"] >= 30 and abs(t["duration"] - d) <= tolerance]
        out.append(cands[0] if len(cands) == 1 else None)
    return out
