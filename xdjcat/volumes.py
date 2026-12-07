"""Détection et classement des volumes montés dans /Volumes."""
import os
import plistlib
import subprocess

AUDIO_EXT = {".mp3", ".wav", ".aif", ".aiff", ".m4a", ".aac", ".mp4"}


def volume_info(mount):
    try:
        out = subprocess.run(["diskutil", "info", "-plist", mount], capture_output=True, check=True, timeout=10).stdout
        info = plistlib.loads(out)
    except (subprocess.SubprocessError, plistlib.InvalidFileException, OSError):
        return {"uuid": None, "optical": False}
    return {
        "uuid": info.get("VolumeUUID") or info.get("DiskUUID"),
        "optical": bool(info.get("OpticalDeviceType") or info.get("OpticalMediaType")),
    }


def _has_audio(mount, limit=2000):
    seen = 0
    for _, _, files in os.walk(mount):
        for f in files:
            if os.path.splitext(f)[1].lower() in AUDIO_EXT:
                return True
            seen += 1
            if seen > limit:
                return False
    return False


def classify(mount):
    if os.path.isfile(os.path.join(mount, "PIONEER", "rekordbox", "export.pdb")):
        return "usb_rekordbox"
    if os.path.isfile(os.path.join(mount, ".TOC.plist")):
        return "cd_audio"
    if volume_info(mount)["optical"] and _has_audio(mount):
        return "cd_data"
    return None


def mounted(root="/Volumes"):
    try:
        return sorted(os.path.join(root, n) for n in os.listdir(root) if not n.startswith("."))
    except OSError:
        return []
