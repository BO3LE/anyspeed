"""Degree mapping: where each note of the source scale goes in the target maqam.

A note keeps its place in the scale and its octave; only the size of the steps changes. The
third degree of a major song becomes the third degree of Rast, wherever Rast's table puts it.
From that, a shift in cents is worked out for every frame:

- inside a stable note the shift is one number, target centre minus sung centre, so the vibrato
  and every small movement around the centre come out exactly as they went in, and a note sung
  a little flat is corrected on the way;
- between notes (glides, grace notes, runs too fast to segment) the shift follows a continuous
  version of the same mapping, so a slide from one degree to the next becomes a slide between
  their new positions.

All pitches here are cents above the tonic unless said otherwise.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter

from anyspeed_contracts import MaqamSpec

from .notes import Segment, voiced_runs
from .specs import SourceMode

__all__ = ["Assignment", "assign", "shift_curve", "target_cents", "warp"]

ORNAMENT_SMOOTH_S = 0.05     # median window for the curve between notes
EDGE_SMOOTH_S = 0.04         # the shift is smoothed over this long so it never steps
FAR_FROM_DEGREE = 40.0       # a note further than this from every source degree is reported


@dataclass(frozen=True)
class Assignment:
    """Where one note sits in the source scale."""

    degree: int               # index into the scale, 0 = tonic
    octave: int               # octaves above the tonic's own octave
    deviation: float          # sung centre minus the source degree it was assigned to (cents)


def assign(cents: float, mode: SourceMode) -> Assignment:
    """The source degree nearest to a note ``cents`` above the tonic."""
    octave, folded = divmod(cents, 1200.0)
    # the tonic an octave up is a candidate too, so a note just under it is not sent down to the seventh
    signed, degree, up = min(((folded - c, d, int(c >= 1200.0)) for c, d in mode.candidates() + ((1200.0, 0),)),
                             key=lambda item: abs(item[0]))
    return Assignment(degree=degree, octave=int(octave) + up, deviation=float(signed))


def target_cents(assignment: Assignment, spec: MaqamSpec) -> float:
    """Where that degree lies in the target maqam, in cents above the tonic."""
    return 1200.0 * assignment.octave + spec.degrees_cents[assignment.degree]


def warp(cents: np.ndarray, mode: SourceMode, spec: MaqamSpec) -> np.ndarray:
    """The continuous form of the mapping: source degrees go to their targets and everything in
    between is interpolated. Periodic in the octave."""
    knots = mode.candidates()
    xs = np.array([c for c, _ in knots] + [1200.0])
    ys = np.array([spec.degrees_cents[d] for _, d in knots] + [1200.0])
    octave = np.floor(cents / 1200.0)
    return np.interp(cents - 1200.0 * octave, xs, ys) + 1200.0 * octave


def shift_curve(c: np.ndarray, segments: list[Segment], hop_s: float, mode: SourceMode, spec: MaqamSpec
                ) -> tuple[np.ndarray, list[Assignment], list[float]]:
    """The shift to apply to every frame, in cents.

    ``c`` is the tracked curve in cents above the tonic (NaN where unvoiced); ``segments`` are
    its stable notes with centres on the same scale. Returns (shift per frame, each note's
    assignment, each note's target centre)."""
    n = len(c)
    shift = np.full(n, np.nan)
    # between notes: the continuous mapping of a lightly smoothed curve
    size = max(1, int(round(ORNAMENT_SMOOTH_S / hop_s)))
    size += 1 - size % 2
    for a, b in voiced_runs(c):
        local = median_filter(c[a:b], size=min(size, (b - a) if (b - a) % 2 else max(1, b - a - 1)), mode="nearest")
        shift[a:b] = warp(local, mode, spec) - local
    # inside notes: one number per note
    assignments: list[Assignment] = []
    targets: list[float] = []
    for seg in segments:
        a = assign(seg.centre, mode)
        t = target_cents(a, spec)
        assignments.append(a)
        targets.append(t)
        shift[seg.start:seg.end] = t - seg.centre
    # unvoiced frames carry no pitch; give them their neighbours' shift so smoothing has no holes
    known = np.flatnonzero(np.isfinite(shift))
    if len(known) == 0:
        return np.zeros(n), assignments, targets
    shift = np.interp(np.arange(n), known, shift[known])
    # take the corners off. The window is short, so only the frames within half of it of a note's
    # edge change; the middle of every note keeps its one number exactly.
    width = max(1, int(round(EDGE_SMOOTH_S / hop_s)))
    if width > 1:
        kernel = np.hanning(width + 2)[1:-1]
        kernel /= kernel.sum()
        padded = np.concatenate((np.full(width, shift[0]), shift, np.full(width, shift[-1])))
        shift = np.convolve(padded, kernel, mode="same")[width:-width]
    return shift, assignments, targets
