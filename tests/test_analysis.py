import numpy as np

from xdjcat import analysis


def ticks_at(bpm, n=400, jitter=0.005, seed=0):
    rng = np.random.default_rng(seed)
    return np.arange(n) * 60.0 / bpm + 0.3 + rng.uniform(-jitter, jitter, n)


def test_refine_bpm_regular_ticks():
    assert analysis.refine_bpm(ticks_at(128.0), coarse=127.6, percival=128.4) == 128


def test_refine_bpm_keeps_fraction():
    assert analysis.refine_bpm(ticks_at(123.4), coarse=123.2, percival=123.5) == 123.4


def test_refine_bpm_octave_from_percival():
    assert analysis.refine_bpm(ticks_at(64.0), coarse=64.0, percival=128.2) == 128


def test_camelot_map():
    assert analysis.camelot("A", "minor") == "8A"
    assert analysis.camelot("Eb", "major") == "5B"
    assert analysis.camelot("C#", "minor") == "12A"


def test_refine_bpm_falls_back_when_ticks_disagree():
    # temps détectés incohérents (régression à ~131) alors que l'estimation globale dit 128
    assert analysis.refine_bpm(ticks_at(131.0), coarse=128.0, percival=128.1) == 128
