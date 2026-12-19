from __future__ import annotations

import numpy as np
import pytest

import maqam
from anyspeed_contracts import PitchTrack
from maqam import checks, pitch

from conftest import SR


@pytest.mark.parametrize("method", ["world", "yin"])
def test_estimators_follow_the_true_pitch(vocals, method):
    audio, truth = vocals["lament"]
    err = checks.tracker_error(audio, truth, method=method)
    assert err["median_abs_cents"] < 5.0
    assert err["gross_over_50_cents"] < 0.03
    assert err["voiced_found"] > 0.97


def test_yin_does_not_jump_an_octave_on_a_high_voice(vocals):
    audio, truth = vocals["call"]                              # soprano: a formant sits on the second harmonic
    assert checks.tracker_error(audio, truth, method="yin")["gross_over_50_cents"] < 0.03


def test_extract_pitch_returns_a_contract_track(vocals):
    audio, _ = vocals["arch"]
    track = maqam.extract_pitch(audio, SR)
    assert isinstance(track, PitchTrack) and track.hop_s == 0.01
    assert len(track.f0_hz) == pitch.frame_count(len(audio), SR, 0.01) == len(track.rms)
    assert abs(track.duration_s - len(audio) / SR) <= 2 * track.hop_s
    assert min(track.rms) >= 0 and max(track.rms) <= 1
    assert PitchTrack.from_dict(track.to_dict()) == track
    finer = maqam.extract_pitch(audio[:SR], SR, hop_s=0.005)
    assert finer.hop_s == 0.005 and len(finer.f0_hz) == 201


def test_silence_and_noise_are_unvoiced():
    assert not any(maqam.extract_pitch(np.zeros(SR, dtype=np.float32), SR).f0_hz)
    noise = 0.1 * np.random.default_rng(0).standard_normal(SR).astype(np.float32)
    for method in ("world", "yin"):
        voiced = np.mean(np.array(pitch.estimate(noise, SR, method=method).f0_hz) > 0)
        assert voiced < 0.15


def test_bad_input_is_refused():
    with pytest.raises(ValueError):
        maqam.extract_pitch(np.zeros(100), 4000)
    with pytest.raises(ValueError):
        maqam.extract_pitch(np.zeros(SR), SR, hop_s=0.2)
    with pytest.raises(ValueError):
        maqam.extract_pitch(np.full(SR, np.nan), SR)
