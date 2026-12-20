"""The real Demucs model. Not part of a default run.

It needs the separation environment (``requirements-separation.txt`` in ``.venv-separation``), the
fetched ``htdemucs`` weights (``separation/worker.py fetch``) and a few seconds of four cores:

    STUDIO_TEST_REAL_SEPARATION=1 .venv/bin/python -m pytest tests/test_separation_real.py

The licence test also needs the library previews (``STUDIO_LIBRARY_AUDIO_DIR``); without them it is skipped.
Nothing here uses the network: the worker refuses every socket while it separates.
"""
from __future__ import annotations

import dataclasses
import json
import os
import subprocess

import numpy as np
import pytest

from studio import audio, licenses
from studio.app import build_studio
from studio.config import Settings
from studio.errors import StudioError
from studio.pipeline import PerformanceRequest, run_performance
from studio.separate import STEMS, WORKER, DemucsSeparator, label

from .conftest import REPO_TRACKS

pytestmark = pytest.mark.skipif(os.environ.get("STUDIO_TEST_REAL_SEPARATION") != "1",
                                reason="runs the real model; set STUDIO_TEST_REAL_SEPARATION=1")


@pytest.fixture
def real(tmp_path, personas_dir) -> Settings:
    """The machine's real separation environment and weights; everything written goes to a temporary folder."""
    installed = Settings.load()
    return dataclasses.replace(Settings(), data_dir=tmp_path / "var", personas_dir=personas_dir, tracks_json=REPO_TRACKS,
                               library_audio_dir=installed.library_audio_dir, inline_jobs=True)


def song(seconds: float = 6.0) -> tuple[np.ndarray, np.ndarray]:
    """A synthetic "song": the built-in sung test tone over a kick drum and a bass note. Returns (mix, vocal)."""
    from studio.sources import synthesize_sample
    n = int(seconds * audio.SR)
    vocal = synthesize_sample()[:n]
    t = np.arange(n) / audio.SR
    bass = 0.25 * np.sin(2 * np.pi * 55.0 * t)
    kick = np.zeros(n)
    burst = np.exp(-np.arange(int(0.12 * audio.SR)) / (0.02 * audio.SR)) * np.sin(2 * np.pi * 60.0 * np.arange(int(0.12 * audio.SR)) / audio.SR)
    for start in range(0, n - len(burst), audio.SR // 2):
        kick[start:start + len(burst)] += 0.5 * burst
    return (0.6 * vocal + bass + kick).astype(np.float32), (0.6 * vocal).astype(np.float32)


def test_the_environment_is_installed_and_says_what_it_is(real):
    studio, _, _ = build_studio(real)
    separator = studio.separator
    assert isinstance(separator, DemucsSeparator) and separator.unavailable_reason() is None, separator.unavailable_reason()
    assert label(separator) == "demucs htdemucs"
    done = subprocess.run([str(real.separation_python), str(WORKER), "info", "--models-dir", str(real.models_dir)],
                          capture_output=True, text=True, timeout=120)
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    assert answer["ok"] and answer["weights"] == "installed" and answer["torch"] and answer["demucs"]
    marker = json.loads((real.models_dir / "htdemucs.json").read_text())
    assert marker["source"].startswith("https://huggingface.co/adefossez/") and len(marker["revision"]) == 40
    assert all(len(entry["sha256"]) == 64 for entry in marker["files"])


def test_a_mix_comes_back_as_four_stems_that_add_up_and_repeat_exactly(real):
    studio, _, _ = build_studio(real)
    separator = studio.separator
    mix, vocal = song()
    stems = separator.separate(mix, audio.SR)
    assert tuple(stems) == STEMS
    assert all(len(stem) == len(mix) and stem.dtype == np.float32 and np.isfinite(stem).all() for stem in stems.values())
    energy = float(np.sum(mix.astype(np.float64) ** 2))
    residual = float(np.sum((mix.astype(np.float64) - sum(stems.values())) ** 2))
    assert residual < 0.1 * energy                                        # the stems add back up to the mix within 10 % of its energy
    # the vocal stem is closer to the vocal that went in than the mix is
    def error(a, b): return float(np.sum((a.astype(np.float64) - b) ** 2))
    assert error(stems["vocals"], vocal) < error(mix, vocal)
    cached = separator.separate(mix, audio.SR)                             # served from var/stems
    assert all(np.array_equal(stems[name], cached[name]) for name in STEMS)
    import shutil
    shutil.rmtree(real.stems_dir)
    again = separator.separate(mix, audio.SR)                              # separated afresh: the same samples
    assert max(float(np.max(np.abs(stems[name] - again[name]))) for name in STEMS) < 1e-6


def test_a_licence_cleared_song_is_sung_and_a_no_derivatives_one_is_refused_before_separation(real):
    studio, personas, _ = build_studio(real)
    rows = json.loads(REPO_TRACKS.read_text(encoding="utf-8"))
    here = [r for r in rows if (real.library_audio_dir / r["audio_file"]).is_file()]
    if not here:
        pytest.skip("the library previews are not on this machine (STUDIO_LIBRARY_AUDIO_DIR)")
    allowed = next(r for r in here if studio.sources.library.verdict(r["id"])[0] == licenses.ALLOWS)
    refused = next(r for r in here if "-nd" in r["license"]["url"])
    persona = personas.get("layan").persona
    with pytest.raises(StudioError) as stopped:
        run_performance(studio, PerformanceRequest(persona=persona, source={"kind": "library", "track_id": refused["id"]},
                                                   duration_s=5.0, provider="local-dsp"), "1" * 32)
    assert stopped.value.code == "license_forbids_changes" and not real.stems_dir.exists()      # nothing was separated
    performance = run_performance(studio, PerformanceRequest(persona=persona, source={"kind": "library", "track_id": allowed["id"]},
                                                             start_s=5.0, duration_s=5.0, provider="local-dsp"), "2" * 32)
    assert performance.origin == "local" and not any("not separated" in w for w in performance.warnings)
    assert len(list(real.stems_dir.rglob("vocals.wav"))) == 1
