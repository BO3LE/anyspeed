from __future__ import annotations

import dataclasses
import math

import numpy as np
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
    assert estimate.confident
    assert not any("uncertain" in w for w in analyses[name].warnings)


def test_a_melody_that_never_rests_on_its_tonic_is_reported_as_uncertain():
    # "open" ends on the fifth and the detector takes the fifth for the tonic. That mistake cannot be
    # avoided from the notes alone; what matters is that the caller is told to check.
    audio, truth = synth.render_melody("open", 155.0, SR, voice="tenor", tempo_bpm=TEMPO, seed=27)
    analysis = engine.analyse(audio, SR)
    assert _class_distance(analysis.tonic.tonic_hz, truth.tonic_hz) > 100.0        # the known miss
    assert analysis.tonic.poor_fit and not analysis.tonic.confident
    assert any("The tonic is uncertain" in w for w in analysis.warnings)
    # the runner-up it names is the true tonic
    assert _class_distance(analysis.tonic.runner_up[0], truth.tonic_hz) < 25.0
    # and with the tonic given, the warning is gone
    assert not any("uncertain" in w for w in engine.retonic(analysis, tonic_hz=truth.tonic_hz).warnings)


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


def test_a_tonic_given_by_hand_may_be_a_note_name_or_hz():
    assert abs(maqam.parse_tonic("D") - 146.832) < 1e-3                    # octave 3 unless one is given
    assert abs(maqam.parse_tonic("A4") - 440.0) < 1e-9
    assert maqam.parse_tonic("Eb") == maqam.parse_tonic("D#") == maqam.parse_tonic(" eb ")
    assert maqam.parse_tonic(196) == maqam.parse_tonic("196") == maqam.parse_tonic("196,0") == 196.0
    for bad in ("H", "", "E half-flat", "D9", 5, 0.0, float("nan"), None, True):
        with pytest.raises(ValueError):
            maqam.parse_tonic(bad)


def test_a_named_tonic_retunes_exactly_as_its_frequency_in_any_octave(analyses):
    analysis = analyses["lament"]
    by_name = maqam.apply(maqam.retonic(analysis, tonic_hz=maqam.parse_tonic("G")), "bayati")
    by_hz = maqam.apply(maqam.retonic(analysis, tonic_hz=440.0 * 2 ** (-14 / 12)), "bayati")      # G3, 14 semitones below A4
    an_octave_up = maqam.apply(maqam.retonic(analysis, tonic_hz=maqam.parse_tonic("G4")), "bayati")
    assert np.allclose(by_name.audio, by_hz.audio, atol=1e-6)
    assert np.allclose(by_name.audio, an_octave_up.audio, atol=1e-6)
    assert by_name.tonic_detected is False and not any("uncertain" in w for w in by_name.warnings)


# ---- regression: real singing is looser than the test vocals (docs/MAQAM_ENGINE.md, 4.6) ----

def test_a_singer_25_cents_out_of_tune_is_not_called_uncertain_when_the_tonic_is_right():
    # Before the fix the bar was a fixed fit of 0.85, set on vocals sung within 8 cents. This vocal (a case
    # of scripts/tonic_eval.py) has its tonic right but fits at 0.76, so it was always reported as uncertain.
    voice = dataclasses.replace(synth.VOICES["alto"], intonation_cents=25.0)
    audio, truth = synth.render_melody("call", 226.0, SR, voice=voice, tempo_bpm=80.0, seed=511)
    analysis = engine.analyse(audio, SR)
    estimate = analysis.tonic
    assert _class_distance(estimate.tonic_hz, truth.tonic_hz) < 25.0
    assert estimate.score < tonic.MIN_SCORE                          # the old fixed bar would have flagged it
    assert estimate.spread_cents > 15.0 and estimate.min_score < estimate.score
    assert estimate.confident and not any("uncertain" in w for w in analysis.warnings)


def test_the_bar_falls_with_the_spread_of_the_notes_but_not_without_limit():
    def est(spread, score=0.8, evidence=10.0):
        return tonic.TonicEstimate(200.0, "major", score, (300.0, "minor", score - 0.2), 0.2, spread, evidence)
    assert est(5.0).min_score == tonic.MIN_SCORE and est(5.0).poor_fit
    assert est(25.0).min_score == pytest.approx(tonic.MIN_SCORE - 15 * tonic.SCORE_PER_SPREAD_CENT)
    assert est(25.0).confident
    assert est(80.0).min_score == tonic.MIN_SCORE_FLOOR and est(80.0, score=0.65).poor_fit
    assert est(25.0, evidence=1.0).little_evidence and not est(25.0, evidence=1.0).confident


def test_spread_is_measured_around_the_singers_own_grid():
    centres = np.array([0.0, 200.0, 400.0, 500.0]) + 37.0               # in tune with each other, not with A = 440
    weights = np.ones(4)
    assert tonic.spread_around_grid(centres, weights) < 1e-6
    rng = np.random.default_rng(0)
    loose = np.repeat([0.0, 200.0, 400.0, 500.0, 700.0], 40) + rng.normal(0.0, 20.0, 200)
    assert 15.0 < tonic.spread_around_grid(loose, np.ones(200)) < 25.0


def test_too_few_held_notes_are_not_enough_to_be_sure():
    audio, _ = synth.render_melody("arch", 146.83, SR, voice="tenor", tempo_bpm=TEMPO, seed=11)
    short = audio[: int(1.6 * SR)]
    analysis = engine.analyse(short, SR)
    assert analysis.tonic.little_evidence and not analysis.tonic.confident
    assert any("uncertain" in w for w in analysis.warnings)


@pytest.mark.parametrize("source", ["bayati", "saba"])
def test_quarter_tone_melodies_are_still_named_as_their_maqam(source):
    # the 12-tone scales are now preferred unless a quarter-tone scale fits clearly better; a melody
    # really sung with neutral degrees must still be read as its maqam
    scale = specs.get_maqam(source).degrees_cents
    audio, _ = synth.render_melody("lament", 204.0, SR, voice="alto", scale=scale, mode=source, tempo_bpm=TEMPO, seed=7)
    estimate = engine.analyse(audio, SR).tonic
    assert estimate.mode == source and _class_distance(estimate.tonic_hz, 204.0) < 20.0
