"""Pitch search: let the unchanged PeakNetFP network find clips whose pitch was shifted.

This is AnySpeed's own addition. It is not part of the PeakNetFP paper and it
does not touch the network or its search (``anyspeed/peaknet``): it only decides
which versions of the clip are handed to them.

The idea. A pitch shift of ``k`` semitones at unchanged tempo is the same thing
as resampling by ``2**(k/12)`` followed by a time-stretch. So resampling the clip
the other way puts the pitch back and leaves a pure tempo change of
``2**(k/12)`` (0.71x to 1.41x for +-6 semitones), and tempo changes are exactly
what PeakNetFP was trained to survive.

The clip's real shift is unknown, so a few hypotheses are tried. The network
still finds a clip that is one semitone off, so hypotheses two semitones apart
cover everything in between:

    0, -2, +2, -4, +4, -6, +6        -> any shift within +-7 semitones

The plain pass (hypothesis 0) always runs first, and when it finds a song
clearly that is the answer: an ordinary clip costs nothing extra and gets the
same result as before. "Clearly" matters. A song found only just above its
threshold is the typical wrong answer for a pitch-shifted clip, and it is rare
for an ordinary one (eval.json: engines.peaknet.pitch_search.searched_rate), so
those clips are searched as well. The six hypotheses are then run and the one
that clears its own threshold by the most is kept.

One semitone off still costs similarity, and on short clips that can be the
difference between "found" and "not found". So the search ends with one refined
pass: the pitch estimate (``pitch.py``) reads what is left of the shift against
the best candidate so far, and the clip is resampled once more to undo exactly
that. If the candidate was right, this pass sees the song at its true pitch.

Anything other than the plain pass must clear its threshold by a margin that is
calibrated in ``pipeline/evaluate.py``: more passes are more chances for a song
that is not in the library to score well by accident. The search itself is in
``service.Recognizer.peaknet_search``.

NumPy only, like the rest of the API.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import SAMPLE_RATE
from .audio import resample

HYPOTHESES_ST = (-2, 2, -4, 4, -6, 6)
# The plain pass ends the search only when its score is at least this far above its threshold.
CLEAR_LEAD = 0.05
# The refined pass is only worth running when the leftover shift is big enough to matter and small
# enough to be believable: a right candidate is at most a semitone off, a wrong one gives any value.
REFINE_MIN_ST = 0.2
REFINE_MAX_ST = 1.5
# The shortest hypothesis is 2**(-6/12) = 0.71x the clip. The decision thresholds are calibrated
# down to 2 s, so the clip itself must be at least 3 s for every hypothesis to stay in that range.
MIN_SECONDS = 3.0
# The sinc reach used for the hypotheses. Half the reach of the upload resampler: the fingerprint
# does not need the last decibels of stop-band, and this step runs up to six times per clip.
_HALF_WIDTH = 8


@dataclass(frozen=True)
class PitchSearchConfig:
    hypotheses_st: tuple[int, ...] = HYPOTHESES_ST
    min_seconds: float = MIN_SECONDS
    clear_lead: float = CLEAR_LEAD

    @classmethod
    def from_thresholds(cls, thresholds: dict) -> "PitchSearchConfig | None":
        """The search is on only when ``index_meta.json`` carries a calibrated margin.

        The margin itself depends on the clip's length and lives with the other
        decision values (``service.DecisionTable``, key ``search_margin``).
        """
        block = thresholds.get("pitch_search")
        if not block or block.get("margin") is None:
            return None
        return cls(
            hypotheses_st=tuple(int(k) for k in block.get("hypotheses_st", HYPOTHESES_ST)),
            min_seconds=float(block.get("min_seconds", MIN_SECONDS)),
            clear_lead=float(block.get("clear_lead", CLEAR_LEAD)),
        )


def hypothesis_rate(st: float) -> int:
    """The sample rate the clip is resampled to in order to undo a shift of ``st`` semitones."""
    return int(round(SAMPLE_RATE * 2.0 ** (st / 12.0)))


def tempo_factor(st: float) -> float:
    """How much longer the clip gets when a shift of ``st`` semitones is undone (exactly as resampled)."""
    return hypothesis_rate(st) / SAMPLE_RATE


def hypothesis_length(n_samples: int, st: float) -> int:
    """Samples in the clip once a shift of ``st`` semitones is undone (what ``undo_shift`` returns)."""
    return n_samples * hypothesis_rate(st) // SAMPLE_RATE


def undo_shift(x: np.ndarray, st: float) -> np.ndarray:
    """Resample ``x`` so that content shifted up by ``st`` semitones is back at its original pitch.

    The result is read at the engines' rate again: for ``st > 0`` it has more
    samples, so it plays slower and lower. Its tempo is ``1 / tempo_factor(st)``
    of the input's.
    """
    if hypothesis_rate(st) == SAMPLE_RATE:
        return x
    return resample(x, SAMPLE_RATE, hypothesis_rate(st), half_width=_HALF_WIDTH)
