from __future__ import annotations

import numpy as np

from maqam import mapping, specs
from maqam.notes import Segment

MODES = specs.source_modes()


def test_a_note_keeps_its_degree_and_octave():
    rast = specs.get_maqam("rast")
    third = mapping.assign(400.0, MODES["major"])
    assert (third.degree, third.octave) == (2, 0)
    assert mapping.target_cents(third, rast) == 350.0
    low_seventh = mapping.assign(-100.0, MODES["major"])           # the seventh below the tonic
    assert (low_seventh.degree, low_seventh.octave) == (6, -1)
    assert mapping.target_cents(low_seventh, rast) == -150.0
    high = mapping.assign(1600.0, MODES["major"])                   # the third an octave up
    assert mapping.target_cents(high, rast) == 1550.0


def test_a_note_just_under_the_octave_is_the_tonic_not_the_seventh():
    a = mapping.assign(1185.0, MODES["minor"])
    assert (a.degree, a.octave) == (0, 1) and a.deviation == -15.0


def test_chromatic_notes_belong_to_a_degree():
    # the raised seventh of a minor song goes where the maqam's seventh is
    assert mapping.assign(1100.0, MODES["minor"]).degree == 6
    # a flat third in a major song is still a third
    assert mapping.assign(300.0, MODES["major"]).degree == 2


def test_saba_as_a_source_keeps_its_narrow_fourth():
    a = mapping.assign(400.0, MODES["saba"])
    assert a.degree == 3
    assert mapping.target_cents(a, specs.get_maqam("nahawand")) == 500.0


def test_the_continuous_mapping_hits_every_degree_and_repeats_at_the_octave():
    for target in specs.list_maqamat("egyptian"):
        for mode in MODES.values():
            x = np.array(mode.degrees_cents)
            assert np.allclose(mapping.warp(x, mode, target), target.degrees_cents)
            assert np.allclose(mapping.warp(x + 1200.0, mode, target), np.array(target.degrees_cents) + 1200.0)
            assert np.allclose(mapping.warp(x - 2400.0, mode, target), np.array(target.degrees_cents) - 2400.0)
            grid = np.linspace(-1200, 2400, 721)
            assert np.all(np.diff(mapping.warp(grid, mode, target)) >= -1e-9)      # never turns back


def test_the_shift_is_one_number_inside_a_note_and_never_steps():
    hop = 0.005
    # two held notes (a major third, then the fifth) joined by a glide, with vibrato on both
    t = np.arange(200) * hop
    vib = 30.0 * np.sin(2 * np.pi * 5.5 * t)
    c = np.concatenate((412.0 + vib, np.linspace(412.0, 700.0, 20), 700.0 + vib))
    segments = [Segment(0, 200, 412.0), Segment(220, 420, 700.0)]
    bayati = specs.get_maqam("bayati")
    shift, assignments, targets = mapping.shift_curve(c, segments, hop, MODES["major"], bayati)
    assert targets == [300.0, 700.0] and [a.degree for a in assignments] == [2, 4]
    assert np.allclose(shift[10:190], 300.0 - 412.0)                # the sung centre, 12 cents sharp, is corrected too
    assert np.allclose(shift[230:410], 0.0)
    assert np.max(np.abs(np.diff(shift))) < 25.0                    # per 5 ms frame: a glide, not a jump
    moved = c + shift
    assert np.allclose(moved[10:190] - 300.0, vib[10:190])          # the vibrato is untouched
