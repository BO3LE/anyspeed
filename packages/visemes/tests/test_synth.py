import numpy as np

from visemes.synth import PHONEME_VISEME, Voice, degree_hz, synthesise

SCORE = [("la", 0, 1), ("_", 2, 1), ("-", None, 1), ("sa", 4, 1), ("ta", 7, 1)]


def test_truth_covers_the_clip_without_gaps():
    audio, truth = synthesise(SCORE, Voice(tonic_hz=147.0), sample_rate=16000)
    assert audio.dtype == np.float32 and audio.ndim == 1
    assert abs(len(audio) / 16000 - truth.duration_s) < 1e-6
    assert truth.segments[0][0] == 0.0 and abs(truth.segments[-1][1] - truth.duration_s) < 1e-9
    for (a0, b0, p0), (a1, b1, p1) in zip(truth.segments, truth.segments[1:]):
        assert abs(b0 - a1) < 1e-9 and b0 > a0 and p0 != p1
    assert all(p in PHONEME_VISEME for _, _, p in truth.segments)


def test_a_melisma_keeps_one_vowel_segment_and_two_notes():
    _, truth = synthesise(SCORE, Voice(tonic_hz=147.0), sample_rate=16000)
    vowels = [(a, b) for a, b, p in truth.segments if p == "a"]
    assert len(truth.notes) == 4
    assert abs((vowels[0][1] - vowels[0][0]) - (2 * 60 / 90 - 0.06)) < 1e-6      # two beats minus the "l"


def test_levels_and_determinism():
    a, _ = synthesise(SCORE, Voice(tonic_hz=147.0, seed=3), sample_rate=16000)
    b, _ = synthesise(SCORE, Voice(tonic_hz=147.0, seed=3), sample_rate=16000)
    assert np.array_equal(a, b)
    assert 0.5 < np.max(np.abs(a)) <= 1.0
    assert np.max(np.abs(a[: int(0.2 * 16000)])) < 1e-3                           # the lead-in is silent


def test_degrees_follow_the_scale_given():
    hijaz = (0.0, 100.0, 400.0, 500.0, 700.0, 800.0, 1000.0)
    assert abs(degree_hz(200.0, hijaz, 7) - 400.0) < 1e-9
    assert abs(1200 * np.log2(degree_hz(200.0, hijaz, 2) / 200.0) - 400.0) < 1e-9
    assert abs(1200 * np.log2(degree_hz(200.0, hijaz, -1) / 200.0) + 200.0) < 1e-9
