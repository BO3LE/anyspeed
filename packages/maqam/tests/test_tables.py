"""The nominal interval tables checked against the maqamat as they are spelled in the 24-tone
(quarter-tone) notation of Arabic music theory, the scale each is usually written on.

Spellings: maqamworld.com (Johnny Farraj and Sami Abu Shumays), the row of each maqam's scale page;
the same as Farraj and Abu Shumays, *Inside Arabic Music* (Oxford University Press, 2019). "d" is a
half-flat: a quarter tone (50 cents) below the natural. The cents are worked out here from the note
names, so this test does not read the engine's own table to check it.
"""
from __future__ import annotations

import pytest

from maqam import specs

NATURAL = {"C": 0, "D": 200, "E": 400, "F": 500, "G": 700, "A": 900, "B": 1100}
SIGN = {"": 0, "b": -100, "#": 100, "d": -50}         # d: half-flat

SPELLED = {
    "rast": "C D Ed F G A Bd",          # Rast on C: E half-flat and B half-flat
    "bayati": "D Ed F G A Bb C",        # Bayati on D
    "hijaz": "D Eb F# G A Bb C",        # Hijaz on D, Nahawand on G
    "saba": "D Ed F Gb A Bb C",         # Saba on D: the diminished fourth G flat
    "nahawand": "C D Eb F G Ab B",      # Nahawand on C, Hijaz on G (B natural)
}


def _cents(spelling: str) -> list[float]:
    names = spelling.split()
    tonic = NATURAL[names[0][0]] + SIGN[names[0][1:]]
    return [float((NATURAL[n[0]] + SIGN[n[1:]] - tonic) % 1200) for n in names]


@pytest.mark.parametrize("maqam_id", list(SPELLED))
def test_nominal_table_is_the_quarter_tone_spelling(maqam_id):
    assert specs.get_maqam(maqam_id, "nominal").degrees_cents == tuple(_cents(SPELLED[maqam_id]))


def test_the_intervals_that_make_each_maqam():
    rast, bayati, hijaz, saba, nahawand = (specs.get_maqam(m).degrees_cents for m in ("rast", "bayati", "hijaz", "saba", "nahawand"))
    assert rast[2] == 350 and rast[6] == 1050                # neutral third and neutral seventh
    assert bayati[1] == 150 and bayati[2] - bayati[1] == 150   # three-quarter-tone steps of jins Bayati
    assert hijaz[2] - hijaz[1] == 300                          # the augmented second of jins Hijaz
    assert saba[1] == 150 and saba[3] == 400                   # Saba's half-flat second and diminished fourth
    assert nahawand[2] == 300 and nahawand[6] - nahawand[5] == 300   # minor third; Hijaz on the fifth


@pytest.mark.parametrize("flavour", list(specs.flavours()))
def test_every_flavour_keeps_the_character_of_each_maqam(flavour):
    """Regional tables move the quarter tones by a few cents, never so far that the maqam changes."""
    for m in specs.list_maqamat(flavour):
        nominal = specs.get_maqam(m.id, "nominal").degrees_cents
        assert len(m.degrees_cents) == 7 and m.degrees_cents[0] == 0
        assert list(m.degrees_cents) == sorted(m.degrees_cents) and m.degrees_cents[-1] < 1200
        assert max(abs(a - b) for a, b in zip(m.degrees_cents, nominal)) <= 40.0, (flavour, m.id)
