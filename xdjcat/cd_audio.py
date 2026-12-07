"""CD audio : sommaire, DiscID MusicBrainz, identification, CD-TEXT, rip."""
import base64
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

MB_URL = "https://musicbrainz.org/ws/2/discid/{}?inc=artist-credits+recordings+labels&fmt=json"
USER_AGENT = "XDJCatalogue/1.0 (catalogue personnel pour Pioneer XDJ-R1)"
DATA_GAP = 11400  # secteurs entre la session audio et la session données d'un CD « enhanced »


def read_toc(mount):
    with open(Path(mount) / ".TOC.plist", "rb") as f:
        toc = plistlib.load(f)
    sessions = sorted(toc["Sessions"], key=lambda s: s.get("Session Number", 1))
    first = sessions[0]
    audio = [t for t in first["Track Array"] if not t.get("Data")]
    leadout = first["Leadout Block"] + 150
    data_after = [t for s in sessions[1:] for t in s["Track Array"] if t.get("Data")]
    if len(sessions) > 1 and data_after:
        leadout = min(t["Start Block"] for t in data_after) + 150 - DATA_GAP
    audio.sort(key=lambda t: t["Point"])
    return {"first": audio[0]["Point"], "last": audio[-1]["Point"], "leadout": leadout,
            "offsets": [t["Start Block"] + 150 for t in audio]}


def disc_id(toc):
    s = "%02X%02X" % (toc["first"], toc["last"])
    offs = [toc["leadout"]] + toc["offsets"]
    s += "".join("%08X" % (offs[i] if i < len(offs) else 0) for i in range(100))
    b = base64.b64encode(hashlib.sha1(s.encode("ascii")).digest()).decode("ascii")
    return b.replace("+", ".").replace("/", "_").replace("=", "-")


def durations(toc):
    bounds = toc["offsets"] + [toc["leadout"]]
    return [round((bounds[i + 1] - bounds[i]) / 75) for i in range(len(toc["offsets"]))]


def _http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _credit(ac):
    return "".join(c.get("name", "") + c.get("joinphrase", "") for c in ac or [])


def lookup_musicbrainz(did):
    """Pressages correspondant au DiscID ; [] si inconnu ou sans réseau."""
    try:
        data = _http_json(MB_URL.format(did))
    except Exception:  # hors ligne, 404 (disque inconnu), JSON invalide
        return []
    out = []
    for rel in data.get("releases", []):
        media = next((m for m in rel.get("media", []) if any(d.get("id") == did for d in m.get("discs", []))),
                     (rel.get("media") or [{}])[0])
        labels = rel.get("label-info") or []
        out.append({
            "artist": _credit(rel.get("artist-credit")),
            "album": rel.get("title", ""),
            "year": (rel.get("date") or "")[:4],
            "label": ((labels[0].get("label") or {}).get("name", "")) if labels else "",
            "tracks": [{"title": t.get("title", ""), "artist": _credit(t.get("artist-credit")) or _credit(rel.get("artist-credit"))}
                       for t in media.get("tracks", [])],
        })
    return out


def parse_cdtext(text):
    out, cur = {"tracks": {}}, None
    fields = {"TITLE": "title", "PERFORMER": "artist"}
    for line in text.splitlines():
        m = re.match(r"CD-TEXT for (Disc|Track\s+(\d+)):", line.strip())
        if m:
            cur = out if m.group(1) == "Disc" else out["tracks"].setdefault(int(m.group(2)), {})
            continue
        m = re.match(r"\s*(TITLE|PERFORMER):\s*(.*)", line)
        if m and cur is not None and m.group(2).strip():
            key = fields[m.group(1)]
            if cur is out:
                key = "album" if key == "title" else "artist"
            cur[key] = m.group(2).strip()
    return out


def read_cdtext():
    """CD-TEXT du disque inséré via cd-info (libcdio) ; None si absent ou outil manquant."""
    exe = shutil.which("cd-info") or ("/opt/homebrew/bin/cd-info" if os.path.exists("/opt/homebrew/bin/cd-info") else None)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--no-header", "--no-device-info", "--no-disc-mode"],
                             capture_output=True, text=True, timeout=60).stdout
    except (subprocess.SubprocessError, OSError):
        return None
    parsed = parse_cdtext(out)
    return parsed if parsed["tracks"] or parsed.get("album") else None


def track_files(mount):
    def num(p):
        m = re.match(r"(\d+)", p.name)
        return int(m.group(1)) if m else 10 ** 6
    return sorted((p for p in Path(mount).iterdir() if p.suffix.lower() in (".aiff", ".aif")), key=num)


def rip(mount, dest_dir, on_progress):
    """Copie chaque piste vers dest_dir/NN.aiff ; un fichier existant n'est jamais remplacé."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    files = track_files(mount)
    out = []
    for i, src in enumerate(files, 1):
        m = re.match(r"(\d+)", src.name)
        dst = dest_dir / ("%02d.aiff" % (int(m.group(1)) if m else i))
        if not dst.exists():
            tmp = dst.with_suffix(".part")
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
        out.append(dst)
        on_progress(i, len(files))
    return out


def write_tags(path, meta):
    from mutagen.aiff import AIFF
    from mutagen.id3 import COMM, TALB, TDRC, TIT2, TPE1, TPUB, TRCK
    f = AIFF(path)
    if f.tags is None:
        f.add_tags()
    t = f.tags
    for frame, key in ((TIT2, "title"), (TPE1, "artist"), (TALB, "album"), (TDRC, "year"), (TPUB, "label")):
        if meta.get(key):
            t.setall(frame.__name__, [frame(encoding=3, text=str(meta[key]))])
    if meta.get("n"):
        t.setall("TRCK", [TRCK(encoding=3, text=str(meta["n"]))])
    if meta.get("cd"):
        t.setall("COMM", [COMM(encoding=3, lang="fra", desc="XDJ", text=meta["cd"])])
    f.save()
