"""Formants stay where they are when the pitch moves by 150 cents either way."""
from __future__ import annotations

import numpy as np
import pytest

from maqam import checks, pitch, resynth, synth

from conftest import SR


@pytest.mark.parametrize("voice,f0,vowel", [("tenor", 155.0, "a"), ("alto", 233.0, "e")])
@pytest.mark.parametrize("cents", [-150.0, 150.0])
def test_pitch_moves_and_the_envelope_does_not(voice, f0, vowel, cents):
    audio, _, _ = synth.steady_vowel(f0, SR, vowel=vowel, voice=voice, dur_s=1.2, seed=5)
    moved = resynth.shift_pitch(audio, SR, cents)
    assert len(moved) == len(audio) and moved.dtype == np.float32

    def median_f0(x):
        f = np.array(pitch.estimate(x, SR, method="yin").f0_hz)
        return float(np.median(f[f > 0]))

    assert abs(1200.0 * np.log2(median_f0(moved) / median_f0(audio)) - cents) < 5.0
    kept = checks.envelope_shift_cents(audio, moved, SR)
    assert abs(kept["shift_cents"]) < 30.0                          # the formants stayed
    assert kept["rms_difference_db"] < 3.0
    # the same measurement on a plain resampling shift shows what "not preserved" looks like
    naive = checks.envelope_shift_cents(audio, resynth.naive_shift(audio, SR, cents), SR)
    assert abs(naive["shift_cents"]) > 100.0 and np.sign(naive["shift_cents"]) == np.sign(cents)


def test_a_shift_curve_per_frame_is_accepted():
    audio, _, _ = synth.steady_vowel(180.0, SR, dur_s=0.8, seed=1)
    n_frames = pitch.frame_count(len(audio), SR, resynth.FRAME_S)
    ramp = np.linspace(0.0, 100.0, n_frames)
    assert len(resynth.shift_pitch(audio, SR, ramp)) == len(audio)


@pytest.mark.parametrize("rate", [8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000])
def test_the_pitch_shift_works_at_every_common_sample_rate(rate):
    # At 24, 48 and 96 kHz WORLD's two analysis steps choose different frame sizes unless told otherwise,
    # and resynthesis then fails; the full evaluation found that at 48 kHz.
    audio, _, _ = synth.steady_vowel(155.0, rate, vowel="a", voice="tenor", dur_s=0.4, seed=6)
    moved = resynth.shift_pitch(audio, rate, 150.0)
    assert len(moved) == len(audio) and moved.dtype == np.float32
    assert float(np.abs(moved).max()) > 0.01
    if rate >= resynth.MIN_RATE:
        frames = resynth.analyse(np.asarray(audio, dtype=np.float64), rate)
        assert frames.envelope.shape == frames.aperiodicity.shape
