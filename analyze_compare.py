#!/usr/bin/env python3
"""Compare l'analyse Essentia (BPM + tonalité) aux valeurs rekordbox d'une clé USB.

Usage : python analyze_compare.py /Volumes/MA_CLE [-j 8] [-o resultats.json]
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rb_catalog  # noqa: E402

SR = 44100
PROFILES = ["edma", "bgate", "temperley", "krumhansl"]

MINOR = {"Ab": 1, "G#": 1, "Eb": 2, "D#": 2, "Bb": 3, "A#": 3, "F": 4, "C": 5, "G": 6,
         "D": 7, "A": 8, "E": 9, "B": 10, "F#": 11, "Gb": 11, "C#": 12, "Db": 12}
MAJOR = {"B": 1, "Cb": 1, "F#": 2, "Gb": 2, "Db": 3, "C#": 3, "Ab": 4, "G#": 4, "Eb": 5,
         "D#": 5, "Bb": 6, "A#": 6, "F": 7, "C": 8, "G": 9, "D": 10, "A": 11, "E": 12}


def camelot(key, scale):
    return f"{MINOR[key]}A" if scale == "minor" else f"{MAJOR[key]}B"


def decode(path):
    """Décode n'importe quel format en mono float32 44,1 kHz via ffmpeg."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def analyze(path):
    import essentia.standard as es
    audio = decode(path)
    bpm, _, conf, _, _ = es.RhythmExtractor2013(method="multifeature", minTempo=70, maxTempo=180)(audio)
    keys = {}
    for p in PROFILES:
        k, s, strength = es.KeyExtractor(profileType=p, sampleRate=SR)(audio)
        keys[p] = [camelot(k, s), round(float(strength), 3)]
    return {"bpm": round(float(bpm), 2), "bpm_conf": round(float(conf), 2), "keys": keys}


def key_relation(a, b):
    """exact / relatif (même chiffre) / voisin (±1 même lettre) / autre."""
    if not a or not b:
        return "n/a"
    na, la, nb, lb = int(a[:-1]), a[-1], int(b[:-1]), b[-1]
    if a == b:
        return "exact"
    if na == nb:
        return "relatif"
    if la == lb and (abs(na - nb) in (1, 11)):
        return "voisin"
    return "autre"


def bpm_relation(ref, got):
    if not ref:
        return "n/a"
    if abs(ref - got) <= 0.5:
        return "exact"
    if abs(ref - got) <= 1.5:
        return "proche"
    for f in (2, 0.5, 1.5, 2 / 3):
        if abs(ref - got * f) <= 1.5:
            return "octave"
    return "autre"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("usb")
    ap.add_argument("-j", "--jobs", type=int, default=os.cpu_count())
    ap.add_argument("-o", "--output", default="comparaison.json")
    args = ap.parse_args()

    tracks, _ = rb_catalog.load(rb_catalog.PDB(os.path.join(args.usb, "PIONEER", "rekordbox", "export.pdb")))
    todo = {tid: t for tid, t in tracks.items() if os.path.isfile(args.usb + t["path"])}
    print(f"{len(todo)}/{len(tracks)} fichiers trouvés, analyse sur {args.jobs} cœurs…", flush=True)

    results = []
    with ProcessPoolExecutor(args.jobs) as ex:
        futs = {ex.submit(analyze, args.usb + t["path"]): t for t in todo.values()}
        for i, f in enumerate(as_completed(futs), 1):
            t = futs[f]
            try:
                r = f.result()
            except Exception as e:  # fichier illisible : on le note et on continue
                print(f"  ✗ {t['title']}: {e}", flush=True)
                continue
            results.append({"title": t["title"], "artist": t["artist"], "rb_bpm": t["bpm"], "rb_key": t["key"], **r})
            if i % 20 == 0:
                print(f"  {i}/{len(todo)}", flush=True)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)

    n = len(results)
    print(f"\n=== {n} morceaux analysés ===")
    print("\nBPM (Essentia vs rekordbox)")
    for cat in ("exact", "proche", "octave", "autre"):
        c = sum(bpm_relation(r["rb_bpm"], r["bpm"]) == cat for r in results)
        print(f"  {cat:8} {c:4}  {100 * c / n:5.1f} %")
    print("\nTonalité (Essentia vs rekordbox) — exact / relatif / voisin / autre")
    for p in PROFILES:
        cnt = {c: sum(key_relation(r["rb_key"], r["keys"][p][0]) == c for r in results)
               for c in ("exact", "relatif", "voisin", "autre")}
        compat = cnt["exact"] + cnt["relatif"] + cnt["voisin"]
        print(f"  {p:10} " + "  ".join(f"{c} {100 * v / n:5.1f}%" for c, v in cnt.items())
              + f"   | mixable {100 * compat / n:5.1f}%")


if __name__ == "__main__":
    main()
