"""Analyse provisoire BPM / tonalité avec Essentia (rekordbox reste la référence)."""
import subprocess

import numpy as np

SR = 44100

MINOR = {"Ab": 1, "G#": 1, "Eb": 2, "D#": 2, "Bb": 3, "A#": 3, "F": 4, "C": 5, "G": 6,
         "D": 7, "A": 8, "E": 9, "B": 10, "F#": 11, "Gb": 11, "C#": 12, "Db": 12}
MAJOR = {"B": 1, "Cb": 1, "F#": 2, "Gb": 2, "Db": 3, "C#": 3, "Ab": 4, "G#": 4, "Eb": 5,
         "D#": 5, "Bb": 6, "A#": 6, "F": 7, "C": 8, "G": 9, "D": 10, "A": 11, "E": 12}


def camelot(key, scale):
    return f"{MINOR[key]}A" if scale == "minor" else f"{MAJOR[key]}B"


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def refine_bpm(ticks, coarse, percival):
    """Régression robuste sur les positions de temps, octave choisie d'après Percival.

    Mesuré sur 151 morceaux : 81 % à ≤ 0,1 BPM de rekordbox et 98 % à ≤ 1,5 (BPM brut : 68 % / 98 %).
    """
    t = np.asarray(ticks, dtype=float)
    bpm = float(coarse)
    if len(t) >= 16:
        # Fenêtre croissante (32, 64, 128… temps) : la période s'affine avant que l'erreur de
        # numérotation des temps ne s'accumule. (L'intervalle médian ne convient pas : les temps
        # détectés sont quantifiés à ~11,6 ms, ce qui fausse le BPM d'environ 1.)
        period = 60.0 / coarse
        n = 32
        while True:
            seg = t[:n]
            idx = np.round((seg - seg[0]) / period)
            a, b = np.polyfit(idx, seg, 1)
            keep = np.abs(seg - (a * idx + b)) < 0.04
            if keep.sum() >= 16:
                a, _ = np.polyfit(idx[keep], seg[keep], 1)
            period = a
            if n >= len(t):
                break
            n *= 2
        bpm = 60.0 / period
    bpm, coarse = _octave(bpm, percival), _octave(float(coarse), percival)
    # garde-fou : une régression partie sur de mauvais temps s'écarte nettement de l'estimation globale
    if abs(bpm - coarse) > 1.0:
        bpm = coarse
    return round(bpm) if abs(bpm - round(bpm)) <= 0.15 else round(bpm, 1)


def _octave(bpm, percival):
    for f in (1, 2, 0.5, 1.5, 2 / 3):
        if abs(bpm * f - percival) <= 1.0:
            return bpm * f
    return bpm


def analyze(path):
    import essentia.standard as es
    audio = decode(path)
    coarse, ticks, _, _, _ = es.RhythmExtractor2013(method="multifeature", minTempo=70, maxTempo=180)(audio)
    percival = es.PercivalBpmEstimator(sampleRate=SR)(audio)
    k1, s1, _ = es.KeyExtractor(profileType="bgate", sampleRate=SR)(audio)
    k2, s2, _ = es.KeyExtractor(profileType="edma", sampleRate=SR)(audio)
    key = camelot(k1, s1)
    return {"bpm": refine_bpm(ticks, coarse, percival), "key": key, "key_doubt": key != camelot(k2, s2)}
