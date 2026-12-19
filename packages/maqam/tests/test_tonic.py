from __future__ import annotations

import math

import pytest

import maqam
from maqam import engine, specs, synth, tonic

from conftest import SR, TEMPO, VOCALS


def _class_distance(a_hz: float, b_hz: float) -> float:
    """Distance between two pitches as pitch classes, in cents (0..600)."""
    return abs((1200.0 * math.log2(a_hz / b_hz) + 600.0) % 1200.0 - 600.0)


@pytest.mark.parametrize("name", list(VOCALS))
def test_tonic_and_mode_of_the_four_test_vocals(analyses, vocals, name):
    truth = vocals[name][1]
    estimate = analyses[name].tonic
    assert _class_distance(estimate.tonic_hz, truth.tonic_hz) < 20.0
    assert estimate.mode == truth.mode


def test_detect_tonic_is_the_contract_form(vocals):
    audio, truth = vocals["arch"]
    tonic_hz, mode = maqam.detect_tonic(maqam.extract_pitch(audio, SR))
    assert isinstance(tonic_hz, float) and mode == "major"
    assert abs(1200.0 * math.log2(tonic_hz / truth.tonic_hz)) < 20.0       # the octave is right too


def test_a_vocal_already_in_a_maqam_is_recognised_as_such():
    rast = specs.get_maqam("rast").degrees_cents
    audio, truth = synth.render_melody("arch", 130.0, SR, voice="tenor", scale=rast, mode="rast", tempo_bpm=TEMPO, seed=5)
    estimate = engine.analyse(audio, SR).tonic
    assert estimate.mode == "rast" and _class_distance(estimate.tonic_hz, 130.0) < 20.0


def test_a_given_tonic_is_kept_and_only_the_mode_is_searched(vocals):
    audio, truth = vocals["lament"]
    track = maqam.extract_pitch(audio, SR)
    estimate = tonic.analyse(track, tonic_hz=truth.tonic_hz * 2)            # any octave
    assert estimate.tonic_hz == truth.tonic_hz * 2 and estimate.mode == "minor"


def test_no_pitch_no_tonic():
    with pytest.raises(ValueError):
        maqam.detect_tonic(maqam.extract_pitch([0.0] * SR, SR))
