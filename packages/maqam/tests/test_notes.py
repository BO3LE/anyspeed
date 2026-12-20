from __future__ import annotations

import math

import numpy as np

import maqam
from anyspeed_contracts import Note, PitchTrack
from maqam import notes

from conftest import SR


def test_every_sung_note_is_found_once_and_centred(vocals):
    audio, truth = vocals["arch"]
    found = maqam.segment_notes(maqam.extract_pitch(audio, SR), tonic_hz=truth.tonic_hz)
    assert all(isinstance(n, Note) for n in found)
    assert len(found) == len(truth.notes)                       # vibrato split nothing, glides added nothing
    for note, sung, centre in zip(found, truth.notes, truth.centres_cents):
        assert sung.start_s - 0.05 <= note.start_s and note.end_s <= sung.end_s + 0.05
        assert abs(note.cents - centre) < 15.0
        assert note.degree is None                              # a degree needs a scale; retune assigns it
    errors = [abs(note.cents - centre) for note, centre in zip(found, truth.centres_cents)]
    assert sorted(errors)[len(errors) // 2] < 5.0


def test_cents_are_left_out_without_a_tonic(vocals):
    audio, _ = vocals["sway"]
    found = maqam.segment_notes(maqam.extract_pitch(audio, SR))
    assert found and all(n.cents is None for n in found)


def test_centre_of_a_note_with_vibrato_ignores_where_the_cycle_is_cut():
    hop = 0.005
    for cycles in (1.3, 1.6, 2.5):
        for phase in (0.0, 1.0, 2.5, 4.0):
            t = np.arange(int(cycles / 5.5 / hop)) * hop
            curve = 700.0 + 40.0 * np.sin(2 * math.pi * 5.5 * t + phase)
            assert abs(notes.centre_cents(curve, hop) - 700.0) < 1.0        # the median alone is up to 17 cents out here
    assert notes.centre_cents(np.full(30, 512.0), hop) == 512.0
    # a scoop into a short note does not drag its centre down
    scooped = np.concatenate((np.linspace(460.0, 500.0, 8), np.full(30, 500.0)))
    assert notes.centre_cents(scooped, hop) == 500.0


def test_a_glide_is_not_a_note_and_a_short_blip_is_dropped():
    hop = 0.005
    f = np.concatenate((np.full(80, 220.0), 220.0 * 2 ** (np.linspace(0, 400, 40) / 1200), np.full(80, 220.0 * 2 ** (400 / 1200)),
                        np.zeros(20), np.full(6, 300.0), np.zeros(20)))
    found = maqam.segment_notes(PitchTrack(hop, tuple(f)), tonic_hz=220.0)
    assert [round(n.cents) for n in found] == [0, 400]


def test_dropouts_are_bridged_and_octave_slips_folded():
    hop = 0.005
    f = np.full(120, 220.0)
    f[40:43] = 0.0                                              # a 15 ms hole
    f[80] = 440.0                                               # a one-frame octave slip
    found = maqam.segment_notes(PitchTrack(hop, tuple(f)), tonic_hz=220.0)
    assert len(found) == 1 and abs(found[0].cents) < 1.0 and found[0].end_s - found[0].start_s > 0.55
