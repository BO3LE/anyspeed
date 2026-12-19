"""Vocal separation: the Demucs adapter, tested against a fake worker (no PyTorch in a default run).

The real model is exercised by ``test_separation_real.py``, which only runs when it is asked for.
"""
from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from studio import audio
from studio.app import build_studio, create_app
from studio.errors import StudioError
from studio.pipeline import NOT_SEPARATED, PerformanceRequest, run_performance
from studio.separate import STEMS, WORKER, DemucsSeparator, SeparationError, label

from .conftest import REPO_TRACKS, as_real, live
from .serving import Served

FAKE_WORKER = Path(__file__).with_name("fake_separation_worker.py")


def install_fake(settings, mode: str = "ok") -> DemucsSeparator:
    """A Demucs separator whose 'separation environment' is this Python and whose worker is the fake one."""
    models = settings.models_dir
    (models / "hub" / "checkpoints").mkdir(parents=True, exist_ok=True)
    weights = models / "hub" / "checkpoints" / "fake-weights.th"
    weights.write_bytes(b"not a model" * 10)
    (models / "htdemucs.json").write_text(json.dumps({"model": "htdemucs", "files": [
        {"path": "hub/checkpoints/fake-weights.th", "bytes": weights.stat().st_size, "sha256": "0" * 64}]}))
    (models / "fake-mode.txt").write_text(mode)
    return DemucsSeparator(python=Path(sys.executable), worker=FAKE_WORKER, models_dir=models, cache_dir=settings.stems_dir,
                           work_dir=settings.work_dir, threads=2, timeout_s=20.0)


def calls(settings) -> list[dict]:
    log = settings.models_dir / "calls.log"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.is_file() else []


def library_track(settings, sample) -> dict:
    """An allowed library track with a (synthetic) audio file in the library folder."""
    rows = json.loads(REPO_TRACKS.read_text(encoding="utf-8"))
    row = next(r for r in rows if "/licenses/by/" in r["license"]["url"])
    settings.library_audio_dir.mkdir(parents=True, exist_ok=True)
    audio.write_mp3(settings.library_audio_dir / row["audio_file"], sample[: 6 * audio.SR])
    return row


def perform(studio, personas, performance_id: str, **kwargs):
    request = PerformanceRequest(persona=personas.get("rashed").persona, duration_s=kwargs.pop("duration_s", 3.0), **kwargs)
    return run_performance(studio, request, performance_id)


# ---------------------------------------------------------------- the adapter

def test_demucs_is_unavailable_until_its_environment_and_weights_are_there(settings):
    separator = install_fake(settings)
    assert separator.available() and separator.unavailable_reason() is None and label(separator) == "demucs htdemucs"
    (settings.models_dir / "hub" / "checkpoints" / "fake-weights.th").write_bytes(b"shorter")
    assert "missing or has changed" in separator.unavailable_reason()
    (settings.models_dir / "htdemucs.json").unlink()
    assert "weights are not installed" in separator.unavailable_reason() and "fetch" in separator.unavailable_reason()
    gone = install_fake(settings)
    gone.python = settings.models_dir / "nowhere" / "python"
    assert "separation environment is not installed" in gone.unavailable_reason() and label(gone) == "pass-through"
    with pytest.raises(SeparationError, match="not installed"):
        gone.separate(np.ones(1000, dtype=np.float32) * 0.1, audio.SR)
    with pytest.raises(ValueError):
        DemucsSeparator(python=Path(sys.executable), models_dir=settings.models_dir, cache_dir=settings.stems_dir,
                        work_dir=settings.work_dir, model="../htdemucs")


def test_an_excerpt_is_separated_once_and_then_served_from_the_cache(settings, sample):
    separator = install_fake(settings)
    mix = sample[: 2 * audio.SR]
    assert separator.cached(mix, audio.SR) is None
    first = separator.separate(mix, audio.SR)
    assert tuple(first) == STEMS and all(len(first[name]) == len(mix) and first[name].dtype == np.float32 for name in STEMS)
    assert np.allclose(sum(first.values()), mix, atol=1e-6)                 # the fake's stems add up to the mix
    assert np.allclose(first["vocals"], 0.5 * mix, atol=1e-6)
    again = separator.separate(mix, audio.SR)
    assert all(np.array_equal(first[name], again[name]) for name in STEMS)      # the very same samples, so the same cache key later
    assert len(calls(settings)) == 1                                        # the worker ran once
    assert all(np.array_equal(separator.cached(mix, audio.SR)[name], first[name]) for name in STEMS)
    separator.separate(sample[audio.SR: 3 * audio.SR], audio.SR)            # another excerpt is another separation
    assert len(calls(settings)) == 2
    call = calls(settings)[0]
    assert (call["command"], call["model"], call["threads"], call["device"]) == ("separate", "htdemucs", 2, "cpu")
    assert not list(settings.work_dir.iterdir())                            # no staging folder is left behind


def test_the_worker_is_given_no_secrets(settings, sample, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "exported-by-mistake")
    monkeypatch.setenv("STUDIO_ELEVENLABS_LIVE", "1")
    install_fake(settings).separate(sample[:audio.SR], audio.SR)
    seen = set(calls(settings)[0]["env"])
    assert not {name for name in seen if "ELEVENLABS" in name or name.startswith("STUDIO_")}
    assert {"OMP_NUM_THREADS", "PYTHONNOUSERSITE"} <= seen


@pytest.mark.parametrize("mode, message", [
    ("fail", "the model fell over"),
    ("crash", "exit 3"),
    ("garbage", "failed"),
    ("missing-stem", "no bass stem"),
])
def test_a_failing_worker_is_an_error_and_leaves_nothing_behind(settings, sample, mode, message):
    separator = install_fake(settings, mode)
    with pytest.raises(SeparationError, match=message):
        separator.separate(sample[:audio.SR], audio.SR)
    assert separator.cached(sample[:audio.SR], audio.SR) is None and not list(settings.work_dir.iterdir())


def test_a_worker_that_hangs_is_stopped(settings, sample):
    separator = install_fake(settings, "hang")
    separator.timeout_s = 1.0
    with pytest.raises(SeparationError, match="longer than 1 s"):
        separator.separate(sample[:audio.SR], audio.SR)


def test_the_real_worker_refuses_to_separate_without_weights_and_without_importing_torch(tmp_path):
    done = subprocess.run([sys.executable, str(WORKER), "separate", "--input", "x.wav", "--output-dir", str(tmp_path / "out"),
                           "--models-dir", str(tmp_path / "models")], capture_output=True, text=True, timeout=30)
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    assert done.returncode == 1 and answer["ok"] is False and "run 'worker.py fetch' once" in answer["error"]
    assert not (tmp_path / "out").exists()


# ---------------------------------------------------------------- in the pipeline: songs are separated, clean vocals are not

def test_a_library_song_is_separated_and_a_clean_vocal_is_not(settings, sample):
    row = library_track(settings, sample)
    studio, personas, _ = build_studio(settings)
    studio.separator = install_fake(settings)
    song = perform(studio, personas, "1" * 32, source={"kind": "library", "track_id": row["id"]}, provider="mock")
    assert len(calls(settings)) == 1 and song.warnings == ()               # separated: nothing to warn about
    perform(studio, personas, "2" * 32, source={"kind": "sample"}, provider="mock")
    assert len(calls(settings)) == 1                                        # a test tone is a vocal already
    perform(studio, personas, "3" * 32, source={"kind": "library", "track_id": row["id"]}, provider="local-dsp")
    assert len(calls(settings)) == 1                                        # the same excerpt again: stems from the cache


def test_recordings_are_clean_vocals_unless_the_server_says_they_are_songs(settings, sample):
    studio, personas, _ = build_studio(settings)
    studio.separator = install_fake(settings)
    meta = studio.sources.uploads.add(_wav(sample[: 3 * audio.SR]), license_text="own recording", filename="take.wav")
    source = {"kind": "recording", "upload_id": meta["upload_id"]}
    perform(studio, personas, "1" * 32, source=source, provider="mock")
    assert calls(settings) == []
    studio.settings = dataclasses.replace(settings, separate_recordings=True)     # STUDIO_SEPARATE_RECORDINGS=1
    perform(studio, personas, "2" * 32, source=source, provider="mock")
    assert len(calls(settings)) == 1


def _wav(samples) -> bytes:
    import io
    import soundfile as sf
    out = io.BytesIO()
    sf.write(out, samples, audio.SR, format="WAV", subtype="PCM_16")
    return out.getvalue()


def test_a_song_that_cannot_be_separated_is_passed_through_with_a_warning(settings, sample):
    row = library_track(settings, sample)
    source = {"kind": "library", "track_id": row["id"]}
    studio, personas, _ = build_studio(settings)                           # nothing installed
    plain = perform(studio, personas, "1" * 32, source=source, provider="mock")
    assert plain.warnings == (f"{NOT_SEPARATED} ({studio.separator.unavailable_reason()}); the whole mix was treated as the vocal.",)
    studio.separator = install_fake(settings, "fail")
    failed = perform(studio, personas, "2" * 32, source=source, provider="mock")
    assert failed.warnings == (f"{NOT_SEPARATED} (RuntimeError: the model fell over); the whole mix was treated as the vocal.",)
    off, off_personas, _ = build_studio(dataclasses.replace(settings, separator="pass-through"))
    never = perform(off, off_personas, "3" * 32, source=source, provider="mock")
    assert never.warnings == (f"{NOT_SEPARATED}: the whole mix was treated as the vocal.",)


def test_a_whole_mix_is_never_sent_to_elevenlabs(settings, fake, sample):
    row = library_track(settings, sample)
    source = {"kind": "library", "track_id": row["id"]}
    studio, personas, ledger = build_studio(live(settings, fake), as_real)  # live is on and rashed has a voice
    unseparated = perform(studio, personas, "1" * 32, source=source, allow_live=True)
    assert (unseparated.origin, unseparated.provider) == ("local", "local-dsp")
    assert fake.requests == [] and ledger.calls() == []                     # nothing was sent, nothing was reserved
    assert any("not sent for conversion" in w for w in unseparated.warnings) and any(NOT_SEPARATED in w for w in unseparated.warnings)
    with pytest.raises(StudioError) as refused:
        perform(studio, personas, "2" * 32, source=source, provider="elevenlabs", allow_live=True)
    assert refused.value.code == "provider_unavailable" and fake.conversions == 0
    studio.separator = install_fake(settings)                               # with real stems the vocal may go
    separated = perform(studio, personas, "3" * 32, source=source, allow_live=True)
    assert (separated.origin, separated.warnings) == ("live", ()) and fake.conversions == 1
    again = perform(studio, personas, "4" * 32, source=source, allow_live=True)
    assert again.origin == "cached" and fake.conversions == 1 and len(calls(settings)) == 1     # no second separation, no second conversion


def test_health_and_estimates_follow_what_is_installed(settings, fake, sample):
    import httpx
    row = library_track(settings, sample)
    app = create_app(live(settings, fake), provider_factory=as_real)
    with Served(app) as served, httpx.Client(base_url=served.url, timeout=30, trust_env=False) as client:
        assert client.get("/health").json()["stages"]["separate"] == "pass-through"
        request = {"persona_id": "rashed", "duration_s": 3.0, "source": {"kind": "library", "track_id": row["id"]}}
        blocked = client.post("/v1/estimate", json=request).json()
        assert (blocked["provider"], blocked["credits"], blocked["allowed"]) == ("local-dsp", 0, True) and "whole mix" in blocked["reason"]
        strict = client.post("/v1/estimate", json={**request, "provider": "elevenlabs"}).json()
        assert strict["allowed"] is False and "whole mix" in strict["reason"]
        app.state.studio.separator = install_fake(settings)                 # as if the environment had just been installed
        assert client.get("/health").json()["stages"]["separate"] == "demucs htdemucs"
        before = client.post("/v1/estimate", json=request).json()
        assert (before["provider"], before["credits"], before["cached"], before["allowed"]) == ("elevenlabs", 60, False, True)
        assert calls(settings) == [] and fake.conversions == 0              # an estimate separates and converts nothing
        job = client.post("/v1/performances", json={**request, "allow_live": True}).json()
        assert job["performance"]["origin"] == "live" and "warnings" not in job
        after = client.post("/v1/estimate", json=request).json()
        assert (after["credits"], after["cached"]) == (0, True)             # the stems and the conversion are both cached now
