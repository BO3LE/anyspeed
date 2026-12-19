"""The acceptance checks of docs/PERSONA_ROADMAP.md, Phase 5, on synthesised vocals whose notes are known.

Scores here are taken from outside the engine (``maqam.checks``): the pitch of the retuned audio is
read with YIN, at the times the test voice was told to sing each note.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

import maqam
from anyspeed_contracts import MAQAM_IDS, MaqamResult
from maqam import checks, engine, notes, pitch, specs, synth

from conftest import SR, TEMPO, VOCALS


@pytest.mark.parametrize("maqam_id", MAQAM_IDS)
@pytest.mark.parametrize("name", list(VOCALS))
def test_four_vocals_land_on_each_maqam(analyses, vocals, name, maqam_id):
    audio, truth = vocals[name]
    result = engine.apply(analyses[name], maqam_id)
    assert isinstance(result, MaqamResult) and result.maqam_id == maqam_id
    assert result.audio.dtype == np.float32 and result.sample_rate == SR
    assert len(result.audio) == len(audio)                          # the contract allows one frame; this is exact
    assert float(np.max(np.abs(result.audio))) <= 1.0
    # measured from outside, against what was sung
    score = checks.score_against_truth(result.audio, SR, truth, checks.truth_targets(truth, specs.get_maqam(maqam_id)))
    assert len(score.measured) >= 0.9 * len(truth.notes)
    assert score.within(15.0) >= 0.8, [(n.index, round(n.error_cents)) for n in score.measured if abs(n.error_cents) > 15]
    # and the engine's own report agrees
    assert result.within_15_cents is not None and result.within_15_cents >= 0.8
    assert len(result.notes_before) == len(result.notes_after) > 0
    assert all(a.degree == b.degree and a.start_s == b.start_s for a, b in zip(result.notes_before, result.notes_after))
    assert result.tonic_detected and result.source_mode == truth.mode


def test_retune_is_the_contract_form_and_takes_a_tonic_and_a_pitch_track(vocals):
    audio, truth = vocals["lament"]
    track = maqam.extract_pitch(audio, SR)                          # 10 ms hop, as the Studio will pass it
    result = maqam.retune(audio, SR, "rast", tonic_hz=truth.tonic_hz, pitch=track)
    assert not result.tonic_detected and result.tonic_hz == truth.tonic_hz
    assert not any("Tonic detected" in w for w in result.warnings)
    score = checks.score_against_truth(result.audio, SR, truth, checks.truth_targets(truth, specs.get_maqam("rast")))
    assert score.within(15.0) >= 0.8
    # notes are reported relative to the tonic and sit on Rast's degrees
    rast = specs.get_maqam("rast").degrees_cents
    off = [abs((n.cents - rast[n.degree] + 600.0) % 1200.0 - 600.0) for n in result.notes_after]
    assert np.mean(np.array(off) <= 15.0) >= 0.8


def test_a_regional_flavour_lands_on_its_own_table(analyses, vocals):
    audio, truth = vocals["arch"]
    egyptian = specs.get_maqam("bayati", "egyptian")
    result = engine.apply(analyses["arch"], "bayati", flavour="egyptian")
    own = checks.score_against_truth(result.audio, SR, truth, checks.truth_targets(truth, egyptian))
    assert own.within(15.0) >= 0.8
    # measured against the nominal table the same audio is audibly elsewhere on the degrees that differ
    nominal = checks.score_against_truth(result.audio, SR, truth, checks.truth_targets(truth, specs.get_maqam("bayati")))
    assert own.median_abs_error < nominal.median_abs_error


def test_vibrato_and_ornaments_come_through_unchanged(analyses, vocals):
    audio, _ = vocals["call"]
    analysis = analyses["call"]
    result = engine.apply(analysis, "hijaz")
    before = notes.cents_curve(pitch.estimate(audio, SR, hop_s=0.005, method="yin"))
    after = notes.cents_curve(pitch.estimate(result.audio, SR, hop_s=0.005, method="yin"))
    match = checks.deviation_match(before, after, analysis.segments)
    assert match["correlation"] > 0.9
    assert 0.85 < match["extent_ratio"] < 1.15


def test_a_wrong_tonic_is_the_callers_to_fix(analyses, vocals):
    audio, truth = vocals["sway"]
    targets = checks.truth_targets(truth, specs.get_maqam("rast"))

    def score(tonic_hz):
        result = engine.apply(engine.retonic(analyses["sway"], tonic_hz=tonic_hz), "rast")
        return checks.score_against_truth(result.audio, SR, truth, targets).within(15.0), result

    right, _ = score(truth.tonic_hz)
    semitone_out, quiet = score(truth.tonic_hz * 2 ** (100 / 1200))
    assert right >= 0.8 and semitone_out < 0.3
    # a tonic on the wrong note of the scale cannot be told from the inside: every note still fits a degree
    assert not any("out of tune with the singer" in w for w in quiet.warnings)
    # a tonic between the notes can, and is reported
    _, loud = score(truth.tonic_hz * 2 ** (50 / 1200))
    assert any("out of tune with the singer" in w for w in loud.warnings)


def test_nothing_to_retune_is_returned_unchanged():
    silence = np.zeros(SR, dtype=np.float32)
    result = maqam.retune(silence, SR, "saba")
    assert np.array_equal(result.audio, silence) and result.within_15_cents is None
    assert result.notes_before == [] and any("No pitched sound" in w for w in result.warnings)
    noise = (0.05 * np.random.default_rng(1).standard_normal(SR)).astype(np.float32)
    assert len(maqam.retune(noise, SR, "saba", tonic_hz=220.0).audio) == SR


def test_a_vocal_already_on_the_maqam_is_not_resynthesised():
    hijaz = specs.get_maqam("hijaz")
    exact = synth.Voice("exact", intonation_cents=0.0, drift_cents=0.0, jitter_cents=0.0, vibrato_cents=0.0)
    audio, truth = synth.render_melody("sway", 160.0, SR, voice=exact, scale=hijaz.degrees_cents, mode="hijaz", tempo_bpm=240.0, seed=2)
    result = maqam.retune(audio, SR, "hijaz", tonic_hz=160.0)
    # with a singer this exact every shift is a cent or two, too small to be worth a vocoder pass
    assert result.source_mode == "hijaz" and result.within_15_cents == 1.0
    assert np.array_equal(result.audio, audio)
    assert any("returned untouched" in w for w in result.warnings)


@pytest.mark.parametrize("rate", [44100, 8000, 48000])
def test_other_sample_rates_come_back_at_their_own_rate_and_length(rate):
    audio, truth = synth.render_melody("sway", 196.0, rate, voice="alto", tempo_bpm=220.0, seed=4)
    result = maqam.retune(audio, rate, "bayati")
    assert result.sample_rate == rate and len(result.audio) == len(audio)
    score = checks.score_against_truth(result.audio, rate, truth, checks.truth_targets(truth, specs.get_maqam("bayati")))
    assert score.within(15.0) >= 0.8


def test_two_step_form_gives_the_same_audio_as_one_call(vocals):
    audio, _ = vocals["arch"]
    one = maqam.retune(audio[:SR * 3], SR, "saba")
    two = maqam.apply(maqam.analyse(audio[:SR * 3], SR), "saba")
    assert np.array_equal(one.audio, two.audio) and one.tonic_hz == two.tonic_hz


def test_calling_a_melody_major_or_minor_at_one_tonic_gives_the_same_audio(analyses):
    # With the chromatic notes attached, each of the twelve semitones belongs to the same degree in major and in
    # minor, so the name of the source scale does not change where a note goes. The tonic does.
    analysis = analyses["lament"]
    tonic_hz = analysis.tonic.tonic_hz
    as_major = engine.retonic(analysis, tonic_hz=tonic_hz, source_mode="major")
    as_minor = engine.retonic(analysis, tonic_hz=tonic_hz, source_mode="minor")
    for maqam_id in ("rast", "hijaz"):
        a, b = engine.apply(as_major, maqam_id), engine.apply(as_minor, maqam_id)
        assert (a.source_mode, b.source_mode) == ("major", "minor")
        assert np.array_equal(a.audio, b.audio)
