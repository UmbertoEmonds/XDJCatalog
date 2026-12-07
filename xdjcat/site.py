"""Génère le site statique (PWA) à partir du catalogue."""
import hashlib
import json
import shutil
import struct
import zlib
from datetime import datetime
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
STATIC = ("index.html", "manifest.webmanifest")


def page_data(catalog):
    with catalog.lock:
        usb = sorted(catalog.data["usb"].values(), key=lambda u: u.get("name", "").lower())
        cds = [catalog.effective_cd(i) for i in catalog.data["cds"]]
    cds.sort(key=lambda c: c.get("number") or 0)
    for c in cds:
        c["code"] = "CD-%03d" % (c.get("number") or 0)
    return {"generated": datetime.now().isoformat(timespec="minutes"), "usb": usb, "cds": cds}


def _png(size, rgb=(79, 209, 255), bg=(13, 15, 18)):
    """Icône : disque clair sur fond sombre (évite une dépendance graphique)."""
    c, r = size / 2, size * 0.36
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            on = d <= r and not (d <= r * 0.18)
            row += bytes(rgb if on else bg)
        rows.append(bytes(row))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def build(catalog, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    data = json.dumps(page_data(catalog), ensure_ascii=False, separators=(",", ":"))
    (out / "data.json").write_text(data, encoding="utf-8")
    for name in STATIC:
        shutil.copyfile(WEB / name, out / name)
    for size in (192, 512):
        p = out / f"icon-{size}.png"
        if not p.exists():
            p.write_bytes(_png(size))
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    h = hashlib.sha1(data.encode())
    for name in STATIC:
        h.update((WEB / name).read_bytes())
    (out / "sw.js").write_text((WEB / "sw.js").read_text().replace("__VERSION__", h.hexdigest()[:12]))
    return out
