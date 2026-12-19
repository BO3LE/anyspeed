"""Shared test material: four synthesised vocals whose notes are known, each analysed once."""
from __future__ import annotations

import pytest

from maqam import engine, synth

SR = 16000
TEMPO = 190.0

# The four acceptance vocals: two major and two minor melodies, four registers, tonics on and off
# the A = 440 Hz grid. (melody, voice, tonic in Hz)
VOCALS = {
    "arch": ("arch", "tenor", 146.83),       # D3
    "lament": ("lament", "alto", 204.0),     # between G3 and G#3
    "call": ("call", "soprano", 270.0),      # between C4 and C#4
    "sway": ("sway", "bass", 98.0),          # G2
}


@pytest.fixture(scope="session")
def vocals():
    """name -> (audio, truth)"""
    return {name: synth.render_melody(melody, tonic, SR, voice=voice, tempo_bpm=TEMPO, seed=11 + k)
            for k, (name, (melody, voice, tonic)) in enumerate(VOCALS.items())}


@pytest.fixture(scope="session")
def analyses(vocals):
    """name -> Analysis with the tonic detected"""
    return {name: engine.analyse(audio, SR) for name, (audio, _) in vocals.items()}
