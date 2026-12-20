"""Pitch search: a pitch-shifted clip is found by undoing the shift, an ordinary clip is left alone.

Synthetic songs only (``conftest.shifted_track``): the same notes can be generated at another
pitch or tempo exactly, so the truth is known without a pitch shifter or a dataset.
"""

from __future__ import annotations

import importlib

import numpy as np
import pytest
from conftest import build_data_dir, shifted_track
from fastapi.testclient import TestClient

from anyspeed import pitch_search
from anyspeed.audio import encode_wav_pcm16
from anyspeed.service import Recognizer

FS = 8000
# Stricter than the uncalibrated defaults of the other tests: the synthetic songs resemble each other,
# and with these values one of them played at the wrong pitch is "not found" by the plain pass,
# as real music is with the calibrated thresholds.
THRESHOLDS = {"classic": 10, "peaknet": 0.68, "peaknet_margin": 0.12, "peaknet_floor": 0.62}
SEARCH = {"pitch_search": {"margin": 0.03}}


def clip(seed: int, seconds: float = 10.0, start_s: float = 2.0, **how) -> np.ndarray:
    x = shifted_track(seed, **how)
    return x[int(start_s * FS) : int((start_s + seconds) * FS)]


@pytest.fixture(scope="module")
def songs() -> list[np.ndarray]:
    return [shifted_track(seed) for seed in range(6)]


@pytest.fixture(scope="module")
def search_dir(tmp_path_factory, songs) -> str:
    return build_data_dir(str(tmp_path_factory.mktemp("search")), songs, {**THRESHOLDS, **SEARCH}, pitch_profiles=True)


@pytest.fixture(scope="module")
def rec(search_dir) -> Recognizer:
    return Recognizer(search_dir)


@pytest.fixture(scope="module")
def plain_rec(tmp_path_factory, songs) -> Recognizer:
    """The same library and thresholds without a calibrated search: PeakNetFP as published."""
    return Recognizer(build_data_dir(str(tmp_path_factory.mktemp("plain")), songs, THRESHOLDS, pitch_profiles=True))


def peaknet(r: Recognizer, x: np.ndarray, debug: bool = False) -> dict:
    return r.identify_samples(x, debug=debug)["engines"]["peaknet"]


# ---- the resampling itself ----------------------------------------------------------------------


def test_undoing_a_shift_moves_the_pitch_back_and_changes_the_length():
    t = np.arange(4 * FS) / FS
    tone = np.sin(2 * np.pi * 440.0 * 2 ** (4 / 12) * t).astype(np.float32)       # A4, four semitones up
    y = pitch_search.undo_shift(tone, 4)
    assert len(y) == pitch_search.hypothesis_length(len(tone), 4)
    assert len(y) / len(tone) == pytest.approx(pitch_search.tempo_factor(4), rel=1e-3)
    spectrum = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    assert np.argmax(spectrum) * FS / len(y) == pytest.approx(440.0, abs=1.5)
    assert pitch_search.undo_shift(tone, 0) is tone                               # nothing to undo
    assert pitch_search.tempo_factor(12) == 2.0 and pitch_search.tempo_factor(-12) == 0.5


def test_config_is_read_from_the_thresholds():
    assert pitch_search.PitchSearchConfig.from_thresholds({"peaknet": 0.6}) is None
    assert pitch_search.PitchSearchConfig.from_thresholds({"pitch_search": {"hypotheses_st": [-2, 2]}}) is None   # no margin: not calibrated
    cfg = pitch_search.PitchSearchConfig.from_thresholds({"pitch_search": {"margin": 0.04, "hypotheses_st": [-3, 3], "min_seconds": 4}})
    assert cfg.hypotheses_st == (-3, 3) and cfg.min_seconds == 4.0 and cfg.clear_lead == pitch_search.CLEAR_LEAD


# ---- off until calibrated -----------------------------------------------------------------------


def test_search_is_off_without_a_calibrated_margin(plain_rec):
    assert plain_rec.search is None
    assert plain_rec.health()["engines"]["peaknet"]["pitch_search"] is False
    p = peaknet(plain_rec, clip(2, shift_st=3))
    assert p["pitch_search"] is None
    assert not (p["matched"] and p["track"]["id"] == "000002")       # the network alone does not find it


# ---- an ordinary clip ---------------------------------------------------------------------------


@pytest.mark.parametrize("how", [{}, {"tempo": 1.4}, {"tempo": 0.7}])
def test_a_clip_at_the_original_pitch_is_answered_by_the_plain_pass(rec, plain_rec, how):
    x = clip(4, **how)
    p, before = peaknet(rec, x), peaknet(plain_rec, x)
    assert p["matched"] and p["track"]["id"] == "000004"
    assert p["pitch_search"] == {"tried_st": [0.0], "chosen_st": 0.0, "plain": {"track_id": "000004", "score": p["score"], "matched": True}}
    for key in ("matched", "score", "threshold", "confidence", "speed", "pitch_st", "offset_s", "candidates"):
        assert p[key] == before[key], key                            # the same answer as without the search


# ---- a pitch-shifted clip -----------------------------------------------------------------------


@pytest.mark.parametrize("shift", [-6, -5, -3, 3, 4, 6])
def test_a_pitch_shifted_clip_is_found_with_its_shift(rec, shift):
    p = peaknet(rec, clip(2, shift_st=shift))
    s = p["pitch_search"]
    assert p["matched"] and p["track"]["id"] == "000002"
    assert not (s["plain"]["matched"] and s["plain"]["track_id"] == "000002")   # the plain pass did not find it
    assert s["tried_st"][:7] == [0.0, -2.0, 2.0, -4.0, 4.0, -6.0, 6.0]
    assert abs(s["chosen_st"] - shift) <= 1.0                        # a neighbouring hypothesis or the refined pass
    assert abs(p["pitch_st"] - shift) < 0.3
    assert abs(p["speed"] - 1.0) < 0.03                              # pitch only: the tempo did not change
    assert p["score"] >= p["threshold"]


@pytest.mark.parametrize(("shift", "tempo"), [(4, 1.25), (-3, 0.8), (-5, 1.3)])
def test_speed_and_pitch_are_both_recovered(rec, shift, tempo):
    p = peaknet(rec, clip(1, start_s=1.0, shift_st=shift, tempo=tempo))
    assert p["matched"] and p["track"]["id"] == "000001"
    assert p["speed"] == pytest.approx(tempo, rel=0.03)              # the true speed, not that of the resampled clip
    assert abs(p["pitch_st"] - shift) < 0.3


def test_the_refined_pass_lands_on_a_shift_between_the_hypotheses(rec):
    s = peaknet(rec, clip(2, shift_st=3))["pitch_search"]
    assert len(s["tried_st"]) == 8 and abs(s["tried_st"][-1] - 3.0) < 0.15
    assert s["chosen_st"] == s["tried_st"][-1]


def test_a_short_shifted_clip_is_found_but_reports_no_speed_or_pitch(rec):
    p = peaknet(rec, clip(4, seconds=3.5, shift_st=3))
    assert p["matched"] and p["track"]["id"] == "000004"
    assert len(p["pitch_search"]["tried_st"]) > 1
    assert p["speed"] is None and p["pitch_st"] is None              # under 5 s, as without the search


def test_clips_below_the_minimum_length_are_not_searched(rec):
    p = peaknet(rec, clip(3, seconds=2.5, shift_st=3))
    assert p["pitch_search"]["tried_st"] == [0.0]


# ---- a song that is not in the library ----------------------------------------------------------


@pytest.mark.parametrize(("seed", "shift"), [(50, 0), (51, 3), (61, -4)])
def test_an_unknown_song_stays_not_found(rec, seed, shift):
    p = peaknet(rec, clip(seed, shift_st=shift))
    assert not p["matched"]
    assert len(p["pitch_search"]["tried_st"]) >= 7                   # it was searched, and still nothing cleared its threshold
    assert p["pitch_search"]["plain"]["matched"] is False


def test_a_searched_result_has_to_clear_the_margin(rec, search_dir):
    x = clip(2, shift_st=6)
    found = peaknet(rec, x)
    strict = Recognizer(search_dir)
    strict.decision.table["search_margin"] = strict.decision.table["search_margin"] + 0.5     # nothing can clear this
    p = peaknet(strict, x)
    assert found["matched"] and not p["matched"]
    assert p["threshold"] > found["threshold"]


# ---- the debug view is on the uploaded clip's axes ----------------------------------------------


def test_debug_axes_are_those_of_the_uploaded_clip(rec):
    x = clip(1, start_s=1.0, shift_st=4, tempo=1.25)
    p = peaknet(rec, x, debug=True)
    d, seconds = p["debug"], len(x) / FS
    assert p["pitch_search"]["chosen_st"] != 0
    assert d["line"]["slope"] == pytest.approx(p["speed"], abs=2e-3)
    assert max(t for t, _, _ in d["peaks"]) <= seconds
    assert max(t for t, _, _ in d["matches"]) <= seconds
    plain_peaks = peaknet(rec, clip(1, start_s=1.0), debug=True)["debug"]["peaks"]
    assert max(f for _, f, _ in d["peaks"]) > max(f for _, f, _ in plain_peaks)     # four semitones up: the peaks sit higher


# ---- through the HTTP API ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client(search_dir):
    mp = pytest.MonkeyPatch()
    mp.setenv("ANYSPEED_DATA_DIR", search_dir)
    mp.setenv("ANYSPEED_RATE_LIMIT", "40")
    for key in ("KV_REST_API_URL", "KV_REST_API_TOKEN", "UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"):
        mp.delenv(key, raising=False)
    import app.main as main

    main = importlib.reload(main)
    yield TestClient(main.app)
    mp.undo()


def test_api_reports_the_search(client):
    assert client.get("/health").json()["engines"]["peaknet"]["pitch_search"] is True
    r = client.post("/v1/identify", params={"source": "speedlab", "true_track_id": "000002", "true_speed": 1.0, "true_pitch_st": -3.0},
                    content=encode_wav_pcm16(clip(2, shift_st=-3), FS), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200
    engines = r.json()["engines"]
    assert engines["classic"]["pitch_search"] is None                # Classic stays as published
    p = engines["peaknet"]
    assert p["matched"] and p["track"]["id"] == "000002"
    assert set(p["pitch_search"]) == {"tried_st", "chosen_st", "plain"}
    assert abs(p["pitch_search"]["chosen_st"] + 3.0) <= 1.0 and abs(p["pitch_st"] + 3.0) < 0.3
