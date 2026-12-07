#!/usr/bin/env python3
"""Génère un catalogue HTML (pour tablette) à partir d'une clé USB exportée par rekordbox.

Lit PIONEER/rekordbox/export.pdb (format DeviceSQL, documenté par Deep Symmetry /
crate-digger) sans dépendance externe, et produit une page autonome listant chaque
playlist avec la position affichée par le XDJ-R1 lors de la navigation.

Usage : python3 rb_catalog.py /Volumes/MA_CLE [-o catalogue.html]
"""
import argparse
import json
import os
import sys
from datetime import datetime

from xdjcat.pdb import PDB, load  # noqa: E402


def render(tracks, playlists, source):
    payload = json.dumps({"tracks": tracks, "playlists": playlists,
                          "generated": datetime.now().strftime("%d/%m/%Y %H:%M"),
                          "source": source}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.html"), encoding="utf-8") as f:
        return f.read().replace("/*__DATA__*/null", payload)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("usb", help="racine de la clé USB (ex. /Volumes/UMBERTO)")
    ap.add_argument("-o", "--output", help="fichier HTML de sortie (défaut : catalogue-<clé>.html)")
    args = ap.parse_args()

    pdb_path = os.path.join(args.usb, "PIONEER", "rekordbox", "export.pdb")
    if not os.path.isfile(pdb_path):
        sys.exit(f"Introuvable : {pdb_path} — la clé a-t-elle été exportée depuis rekordbox ?")

    tracks, playlists = load(PDB(pdb_path))
    name = os.path.basename(os.path.normpath(args.usb))
    out = args.output or f"catalogue-{name}.html"
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(tracks, playlists, name))
    print(f"{len(tracks)} morceaux, {len(playlists)} playlists → {out}")
    for p in playlists:
        if len(p["tracks"]) > 99:
            print(f"  ⚠ « {' › '.join(p['path'])} » : {len(p['tracks'])} morceaux (l'écran n'affiche que 2 chiffres)")


if __name__ == "__main__":
    main()
