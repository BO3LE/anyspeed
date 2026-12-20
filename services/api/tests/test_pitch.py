"""Pitch-offset estimate: recover a known shift from synthetic songs (no dataset needed)."""

from __future__ import annotations

import numpy as np
import pytest

from anyspeed import pitch

from conftest import shifted_track as synth

FS = 8000


@pytest.fixture(scope="module")
def profiles():
    return pitch.PitchProfiles.build([synth(s) for s in range(4)])


@pytest.mark.parametrize("shift", [-6, -3, -1, 0, 1, 2, 4, 6])
def test_recovers_known_shift(profiles, shift):
    est = profiles.estimate(synth(2, shift_st=shift), track=2, t0_s=0.0, t1_s=20.0)
    assert est is not None and abs(est - shift) < 0.3


def test_recovers_shift_through_a_tempo_change(profiles):
    q = synth(1, shift_st=3, tempo=1.4)          # 14 s of the 20 s song, 1.4x faster
    est = profiles.estimate(q, track=1, t0_s=0.0, t1_s=20.0)
    assert est is not None and abs(est - 3) < 0.4


def test_fractional_shift(profiles):
    est = profiles.estimate(synth(0, shift_st=1.5), track=0, t0_s=0.0, t1_s=20.0)
    assert est is not None and abs(est - 1.5) < 0.3


def test_reference_window_clamps_to_the_track(profiles):
    assert profiles.reference(0, 18.0, 60.0) is not None      # past the end
    assert profiles.reference(0, 100.0, 120.0) is not None    # entirely past: nearest frame


def test_save_load_roundtrip(profiles, tmp_path):
    path = str(tmp_path / "p.npz")
    profiles.save(path)
    again = pitch.PitchProfiles.load(path)
    assert again.n_tracks == profiles.n_tracks
    assert np.array_equal(again.frames, profiles.frames)


def test_silence_gives_no_estimate(profiles):
    assert profiles.estimate(np.zeros(FS * 5, dtype=np.float32), 0, 0.0, 5.0) is None


# ---- through the recognizer ------------------------------------------------------------------

def _recognizer_with_profiles(data_dir, library, tmp_path):
    import shutil

    from anyspeed.service import Recognizer

    out = str(tmp_path / "with_pitch")
    shutil.copytree(data_dir, out)
    pitch.PitchProfiles.build(library).save(f"{out}/pitch_profiles.npz")
    return Recognizer(out)


def test_recognizer_reports_pitch_only_with_profiles(data_dir, library, tmp_path):
    from anyspeed.service import Recognizer

    clip = library[0][int(3 * FS): int(13 * FS)]            # 10 s, original pitch and speed
    plain = Recognizer(data_dir)
    assert plain.health()["engines"]["peaknet"]["pitch"] is False
    assert plain.identify_samples(clip)["engines"]["peaknet"]["pitch_st"] is None

    rec = _recognizer_with_profiles(data_dir, library, tmp_path)
    assert rec.health()["engines"]["peaknet"]["pitch"] is True
    res = rec.identify_samples(clip)
    pn, cl = res["engines"]["peaknet"], res["engines"]["classic"]
    assert pn["track"]["id"] == "000000"
    assert pn["pitch_st"] is not None and abs(pn["pitch_st"]) < 0.5
    assert cl["pitch_st"] is None                            # Classic never estimates a pitch


def test_short_clip_has_no_pitch(data_dir, library, tmp_path):
    rec = _recognizer_with_profiles(data_dir, library, tmp_path)
    res = rec.identify_samples(library[0][: int(3 * FS)])
    assert res["engines"]["peaknet"]["speed"] is None and res["engines"]["peaknet"]["pitch_st"] is None
