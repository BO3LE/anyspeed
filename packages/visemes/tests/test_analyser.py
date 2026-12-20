"""The analyser against synthesised singing whose content is known exactly, and against silence."""
import numpy as np
import pytest
from anyspeed_contracts import VISEME_IDS, ContractError, ExpressionTrack, PitchTrack, VisemeTrack

from visemes import EXPRESSION_HOP_S, analyse
from visemes.synth import Voice, synthesise

SR = 16000
LOW = Voice(tonic_hz=110.0, tract=1.0, seed=1)        # a low voice with a long tract
HIGH = Voice(tonic_hz=233.0, tract=1.17, seed=2)      # a high voice with a short one
CLOSED = {"sil", "PP", "DD", "kk"}


def label_at(track: VisemeTrack, t: float) -> str:
    current = track.cues[0]
    for cue in track.cues:
        if cue.t > t:
            break
        current = cue
    return current.v


def share(track: VisemeTrack, a: float, b: float, label: str) -> float:
    ts = np.arange(a, b, 0.005)
    return float(np.mean([label_at(track, t) == label for t in ts]))


def test_silence_gives_a_closed_mouth_and_no_expression():
    vis, expr = analyse(np.zeros(SR, dtype=np.float32), SR)
    assert [(c.t, c.v, c.w) for c in vis.cues] == [(0.0, "sil", 0.0)]
    assert vis.duration_s == 1.0 and set(expr.energy) == {0.0} and set(expr.pitch) == {None} and expr.onsets_s == ()


def test_noise_at_the_floor_is_still_silence():
    rng = np.random.default_rng(0)
    vis, _ = analyse((rng.standard_normal(SR) * 1e-4).astype(np.float32), SR)
    assert {c.v for c in vis.cues} == {"sil"}


@pytest.mark.parametrize("voice", [LOW, HIGH], ids=["low", "high"])
@pytest.mark.parametrize("phoneme,viseme", [("a", "aa"), ("e", "E"), ("i", "I"), ("o", "O"), ("u", "U")])
def test_sustained_vowels_are_named(voice, phoneme, viseme):
    audio, truth = synthesise([(phoneme, 0, 2), ("-", None, 1), (phoneme, 2, 2)], voice, sample_rate=SR)
    vis, _ = analyse(audio, SR)
    for a, b, p in truth.segments:
        if p == phoneme:
            assert share(vis, a + 0.06, b - 0.06, viseme) > 0.9, [(c.t, c.v) for c in vis.cues]


@pytest.mark.parametrize("voice", [LOW, HIGH], ids=["low", "high"])
def test_the_mouth_opens_and_closes_with_the_sound(voice):
    score = [("a", 0, 1.5), ("-", None, 1), ("o", 2, 1.5), ("-", None, 1), ("i", 4, 1.5), ("-", None, 0.75), ("e", 2, 1.5)]
    audio, truth = synthesise(score, voice, sample_rate=SR)
    vis, _ = analyse(audio, SR)
    opens = [c.t for prev, c in zip(vis.cues, vis.cues[1:]) if prev.v in CLOSED and c.v not in CLOSED]
    closes = [c.t for prev, c in zip(vis.cues, vis.cues[1:]) if prev.v not in CLOSED and c.v in CLOSED]
    true_opens = [a for a, _, p in truth.segments if p != "-"]
    true_closes = [b for _, b, p in truth.segments if p != "-"]
    assert len(opens) == len(true_opens) and len(closes) == len(true_closes)
    assert max(abs(x - y) for x, y in zip(opens, true_opens)) <= 0.03
    assert max(abs(x - y) for x, y in zip(closes, true_closes)) <= 0.03


def test_fricatives_are_told_apart():
    audio, truth = synthesise([("sa", 0, 1), ("Sa", 0, 1), ("fa", 0, 1)], LOW, sample_rate=SR)
    vis, _ = analyse(audio, SR)
    wanted = {"s": "SS", "S": "CH", "f": "FF"}
    for a, b, p in truth.segments:
        if p in wanted:
            assert share(vis, a + 0.02, b - 0.02, wanted[p]) > 0.8, (p, [(c.t, c.v) for c in vis.cues])


def test_a_stop_is_a_closed_mouth_but_not_a_rest():
    audio, truth = synthesise([("a", 0, 1), ("pa", 0, 1), ("ta", 0, 1), ("ka", 0, 1), ("-", None, 1), ("a", 0, 1)], LOW, sample_rate=SR)
    vis, _ = analyse(audio, SR)
    wanted = {"p": "PP", "t": "DD", "k": "kk"}
    for a, b, p in truth.segments:
        if p in wanted:
            assert label_at(vis, a + 0.03) == wanted[p], (p, [(c.t, c.v) for c in vis.cues])
        if p == "-" and 0 < a and b < truth.duration_s:
            assert label_at(vis, (a + b) / 2) == "sil"


def test_a_nasal_between_vowels_narrows_the_mouth():
    audio, truth = synthesise([("a", 0, 1.5), ("ma", 0, 1.5), ("na", 0, 1.5)], HIGH, sample_rate=SR)
    vis, _ = analyse(audio, SR)
    for a, b, p in truth.segments:
        if p in ("m", "n"):
            assert label_at(vis, (a + b) / 2) == "nn"


def test_the_tracks_follow_the_contract():
    score = [("la", 0, 1), ("le", 2, 1, 0.5), ("-", None, 0.5), ("Su", 4, 2), ("ti", 2, 1), ("mo", 0, 1)]
    audio, truth = synthesise(score, HIGH, sample_rate=SR)
    vis, expr = analyse(audio, SR)
    assert isinstance(vis, VisemeTrack) and isinstance(expr, ExpressionTrack)
    assert VisemeTrack.from_dict(vis.to_dict()) == vis and ExpressionTrack.from_dict(expr.to_dict()) == expr
    assert vis.cues[0].t == 0.0 and vis.cues[-1].t < vis.duration_s == pytest.approx(truth.duration_s)
    assert all(c.v in VISEME_IDS and 0.0 <= c.w <= 1.0 for c in vis.cues)
    assert all(b.t - a.t >= 0.01 for a, b in zip(vis.cues, vis.cues[1:]))
    assert expr.hop_s == EXPRESSION_HOP_S and len(expr.energy) == len(expr.pitch) == 1 + int(truth.duration_s / EXPRESSION_HOP_S)


def test_energy_and_melody_are_reported():
    score = [("a", 0, 1), ("_", 2, 1), ("_", 4, 1), ("_", 7, 1), ("-", None, 1), ("a", 0, 1, 0.25)]
    audio, truth = synthesise(score, LOW, sample_rate=SR)
    _, expr = analyse(audio, SR)
    at = lambda t: int(round(t / expr.hop_s))                                     # noqa: E731
    notes = truth.notes
    mids = [expr.pitch[at((a + b) / 2)] for a, b, _ in notes[:4]]
    assert all(m is not None for m in mids) and mids == sorted(mids) and mids[3] - mids[0] == pytest.approx(1.0, abs=0.08)
    rest = next((a, b) for a, b, p in truth.segments if p == "-" and a > 1)
    assert expr.energy[at(sum(rest) / 2)] == 0.0 and expr.pitch[at(sum(rest) / 2)] is None
    loud, soft = expr.energy[at(sum(notes[0][:2]) / 2)], expr.energy[at(sum(notes[4][:2]) / 2)]
    assert loud > 0.8 and 0.05 < soft < loud - 0.2
    # one start per note: the first, three pitch steps inside the melisma, and the soft one after the rest
    assert len(expr.onsets_s) == 5
    assert max(abs(t - a) for t, (a, _, _) in zip(expr.onsets_s, notes)) < 0.06


def test_a_pitch_track_from_the_maqam_engine_is_used_as_given():
    audio, truth = synthesise([("a", 0, 2), ("_", 4, 2)], LOW, sample_rate=SR)
    hop = 0.01
    flat = PitchTrack(hop, tuple(150.0 for _ in range(int(truth.duration_s / hop) + 1)))
    _, expr = analyse(audio, SR, pitch=flat)
    voiced = [p for p in expr.pitch if p is not None]
    assert voiced and set(voiced) == {0.0}
    silent = PitchTrack(hop, tuple(0.0 for _ in range(int(truth.duration_s / hop) + 1)))
    vis, expr = analyse(audio, SR, pitch=silent)
    assert set(expr.pitch) == {None} and not ({c.v for c in vis.cues} & {"aa", "E", "I", "O", "U"})


@pytest.mark.parametrize("rate", [22050, 44100])
def test_the_sample_rate_does_not_change_the_answer(rate):
    score = [("la", 0, 1), ("so", 2, 1), ("-", None, 0.5), ("ti", 4, 1)]
    ref, _ = analyse(synthesise(score, LOW, sample_rate=SR)[0], SR)
    vis, _ = analyse(synthesise(score, LOW, sample_rate=rate)[0], rate)
    assert [c.v for c in vis.cues] == [c.v for c in ref.cues]
    assert max(abs(a.t - b.t) for a, b in zip(vis.cues, ref.cues)) <= 0.02


def test_input_shapes():
    audio, _ = synthesise([("a", 0, 1)], LOW, sample_rate=SR)
    mono, _ = analyse(audio, SR)
    stereo, _ = analyse(np.stack([audio, audio], axis=1), SR)
    assert [c.v for c in stereo.cues] == [c.v for c in mono.cues]
    as_list, _ = analyse(audio.astype(np.float64).tolist(), SR)
    assert [c.v for c in as_list.cues] == [c.v for c in mono.cues]
    with pytest.raises(ContractError):
        analyse(np.zeros(10, dtype=np.float32), SR)
    with pytest.raises(ValueError):
        analyse(np.zeros((4, 4, 4), dtype=np.float32), SR)
