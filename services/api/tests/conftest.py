"""Shared fixtures: a tiny synthetic library so the tests need no dataset."""

from __future__ import annotations

import json
import os
import shutil

import numpy as np
import pytest

from anyspeed.classic import ClassicIndex
from anyspeed.peaknet import PeakNetFP, PeakNetIndex
from anyspeed.peaknet.frontend import peaks_from_audio
from anyspeed.pitch import PitchProfiles

HERE = os.path.dirname(os.path.abspath(__file__))
WEIGHTS = os.path.join(HERE, "..", "data", "peaknet_weights.npz")
FS = 8000


def synth_track(seed: int, seconds: float = 20.0) -> np.ndarray:
    """A deterministic 'song': decaying notes with harmonics over light noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * FS)) / FS
    x = 0.01 * rng.standard_normal(len(t))
    for _ in range(int(seconds * 3)):
        f0 = rng.uniform(180, 1400)
        start = rng.uniform(0, seconds - 0.3)
        env = np.where(t >= start, np.exp(-(t - start) * rng.uniform(2.0, 7.0)), 0.0)
        for h in range(1, 4):
            x += rng.uniform(0.1, 0.3) / h * env * np.sin(2 * np.pi * f0 * h * t + rng.uniform(0, 6.28))
    return (0.8 * x / np.max(np.abs(x))).astype(np.float32)


@pytest.fixture(scope="session")
def library() -> list[np.ndarray]:
    return [synth_track(seed) for seed in range(6)]


def shifted_track(seed: int, seconds: float = 20.0, shift_st: float = 0.0, tempo: float = 1.0) -> np.ndarray:
    """A 'song' that can be played at another pitch or tempo: the same notes for the same seed.

    ``shift_st`` moves every pitch and leaves the timing alone; ``tempo`` moves the timing and
    leaves the pitch alone. Exact by construction, so the tests need no pitch shifter.
    """
    rng = np.random.default_rng(seed)
    n = int(seconds / tempo * FS)
    t = np.arange(n) / FS
    x = 0.01 * np.random.default_rng(seed + 1000).standard_normal(n)   # separate stream: notes stay identical at any tempo
    k = 2.0 ** (shift_st / 12.0)
    for _ in range(int(seconds * 3)):
        f0 = rng.uniform(180, 1400) * k
        start = rng.uniform(0, seconds - 0.3) / tempo
        env = np.where(t >= start, np.exp(-(t - start) * rng.uniform(2.0, 7.0) * tempo), 0.0)
        for h in range(1, 4):
            x += rng.uniform(0.1, 0.3) / h * env * np.sin(2 * np.pi * f0 * h * t + rng.uniform(0, 6.28))
    return (0.8 * x / np.max(np.abs(x))).astype(np.float32)


def build_data_dir(out: str, library: list[np.ndarray], thresholds: dict, pitch_profiles: bool = False) -> str:
    """Write an API data directory for ``library`` (the real model weights, everything else synthetic)."""
    if not os.path.exists(WEIGHTS):
        pytest.skip("peaknet_weights.npz missing - run pipeline/convert_weights.py")
    shutil.copy(WEIGHTS, os.path.join(out, "peaknet_weights.npz"))
    tracks = [
        {"id": f"{i:06d}", "title": f"Synthetic {i}", "artist": "Test Signal" if i % 2 else "Other Artist", "album": None,
         "genre": "Rock" if i < 3 else "Electronic", "duration_s": len(x) / FS,
         "license": {"name": "CC0", "url": None}, "fma_url": None, "audio_file": f"{i:06d}.mp3"}
        for i, x in enumerate(library)
    ]
    with open(os.path.join(out, "tracks.json"), "w") as fh:
        json.dump(tracks, fh)
    ClassicIndex.build(library).save(os.path.join(out, "classic_index.npz"))
    model = PeakNetFP.load(WEIGHTS)
    index = PeakNetIndex.build([model.embed(peaks_from_audio(x)) for x in library])
    index.save(os.path.join(out, "peaknet_db.npz"), os.path.join(out, "peaknet.faiss"))
    if pitch_profiles:
        PitchProfiles.build(library).save(os.path.join(out, "pitch_profiles.npz"))
    with open(os.path.join(out, "index_meta.json"), "w") as fh:
        json.dump({"thresholds": thresholds, "seconds_indexed": sum(len(x) for x in library) / FS}, fh)
    return out


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory, library) -> str:
    """An API data directory built from the synthetic library and the real model weights."""
    return build_data_dir(str(tmp_path_factory.mktemp("data")), library, {"classic": 10, "peaknet": 0.55})
