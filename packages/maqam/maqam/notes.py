"""Note segmentation: a pitch curve -> the stable notes in it.

A sung note is not a flat line: it is reached by a glide, wobbles with vibrato and drifts. The
segmenter therefore works on a copy of the curve with the vibrato taken out (a median filter
about one vibrato period long), cuts it where that copy leaves a band around the running
centre, and keeps only the pieces that hold still long enough. What is left over (glides,
grace notes, runs faster than the filter) belongs to no note; the retuner treats it separately.

All pitches inside this module are cents above ``REF_HZ``; unvoiced frames are NaN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter

from anyspeed_contracts import Note, PitchTrack

__all__ = ["REF_HZ", "Segment", "cents_curve", "centre_cents", "find_segments", "segment_notes", "to_notes", "voiced_runs"]

REF_HZ = 55.0                # A1; only a reference for the internal cents scale

SMOOTH_S = 0.15              # median window that removes vibrato (one period at about 6.7 Hz)
BAND_CENTS = 45.0            # a note ends when the smoothed curve leaves this band around its centre
CORE_CENTS = 30.0            # the stable part of a note stays within this of its centre
MIN_NOTE_S = 0.08            # a stable part shorter than this is an ornament, not a note
MERGE_CENTS = 35.0           # neighbours closer than this, with no gap, are one note
BRIDGE_GAP_S = 0.03          # unvoiced holes up to this long inside a note are tracker dropouts
MIN_RUN_S = 0.03             # voiced islands shorter than this are tracker noise
VIBRATO_HZ = (4.0, 8.0)      # where a vibrato is looked for when a note's centre is measured
VIBRATO_MIN_S = 0.20         # a note needs this much stable time for the vibrato fit
VIBRATO_MIN_CENTS = 8.0      # and a wobble at least this deep
VIBRATO_FIT = 0.3            # and the fit must leave no more than this share of the movement unexplained


@dataclass(frozen=True)
class Segment:
    """A note in frames: its stable part is ``[start, end)``; ``centre`` is in cents above REF_HZ."""

    start: int
    end: int
    centre: float


def cents_curve(pitch: PitchTrack) -> np.ndarray:
    """The track in cents above REF_HZ, NaN where unvoiced, with tracker dropouts bridged,
    stray islands removed and single-frame octave slips folded back."""
    f0 = np.asarray(pitch.f0_hz, dtype=np.float64)
    c = np.full(len(f0), np.nan)
    voiced = f0 > 0
    c[voiced] = 1200.0 * np.log2(f0[voiced] / REF_HZ)
    hop = pitch.hop_s
    gap = max(1, int(round(BRIDGE_GAP_S / hop)))
    island = max(1, int(round(MIN_RUN_S / hop)))
    # bridge short holes between voiced frames that agree in pitch
    runs = voiced_runs(c)
    for (a0, b0), (a1, b1) in zip(runs, runs[1:]):
        if a1 - b0 <= gap and abs(c[a1] - c[b0 - 1]) < 100.0:
            c[b0:a1] = np.interp(np.arange(b0, a1), [b0 - 1, a1], [c[b0 - 1], c[a1]])
    # drop islands too short to be sung
    for a, b in voiced_runs(c):
        if b - a < island:
            c[a:b] = np.nan
    # fold back octave slips that last a frame or two
    for a, b in voiced_runs(c):
        if b - a >= 5:
            local = median_filter(c[a:b], size=5, mode="nearest")
            slip = np.round((c[a:b] - local) / 1200.0)
            c[a:b] -= 1200.0 * np.where(np.abs(c[a:b] - local - 1200.0 * slip) < 80.0, slip, 0.0)
    return c


def voiced_runs(c: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of every stretch of voiced frames."""
    v = np.isfinite(c).astype(np.int8)
    edges = np.flatnonzero(np.diff(np.concatenate(([0], v, [0]))))
    return [(int(a), int(b)) for a, b in zip(edges[0::2], edges[1::2])]


def _odd(n: float) -> int:
    k = max(1, int(round(n)))
    return k if k % 2 else k + 1


def smooth_run(c_run: np.ndarray, hop_s: float, window_s: float = SMOOTH_S) -> np.ndarray:
    """Median-smooth one voiced run."""
    size = _odd(window_s / hop_s)
    if size > len(c_run):
        size = len(c_run) if len(c_run) % 2 else len(c_run) - 1
    return median_filter(c_run, size=size, mode="nearest") if size > 1 else c_run.copy()


def centre_cents(values: np.ndarray, hop_s: float) -> float:
    """The centre of a note's stable part.

    The median, which a scoop at the start or a few frames of glide at the end barely move. A
    note that holds a steady vibrato is the exception: cut anywhere but at a whole number of
    cycles, both its mean and its median lean towards the half-cycle left over. So when a
    constant plus one sinusoid (4-8 Hz) fits the note well, the constant of that fit is used."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return float("nan")
    median = float(np.median(v))
    if len(v) * hop_s < VIBRATO_MIN_S:
        return median
    t = np.arange(len(v)) * hop_s
    total = float(np.sum((v - np.mean(v)) ** 2))
    if total < 1e-9:
        return median
    best_res, best_c, best_amp = total, median, 0.0
    for f in np.arange(VIBRATO_HZ[0], VIBRATO_HZ[1] + 1e-9, 0.25):
        basis = np.stack((np.ones_like(t), np.sin(2 * math.pi * f * t), np.cos(2 * math.pi * f * t)), axis=1)
        coef, *_ = np.linalg.lstsq(basis, v, rcond=None)
        res = float(np.sum((v - basis @ coef) ** 2))
        if res < best_res:
            best_res, best_c, best_amp = res, float(coef[0]), float(np.hypot(coef[1], coef[2]))
    # accept the fit only when there is a real vibrato and it accounts for nearly all the movement
    if best_amp >= VIBRATO_MIN_CENTS and best_res < VIBRATO_FIT * total and abs(best_c - median) < best_amp:
        return best_c
    return median


def _segment_run(s: np.ndarray, raw: np.ndarray, hop_s: float) -> list[Segment]:
    """Notes of one voiced run. ``s`` is the smoothed curve, ``raw`` the curve as tracked."""
    n = len(s)
    min_frames = max(2, int(round(MIN_NOTE_S / hop_s)))
    # 1. greedy pieces: extend while the smoothed curve stays near the piece's running centre
    pieces: list[tuple[int, int]] = []
    i = 0
    while i < n:
        j = i + 1
        centre = s[i]
        while j < n and abs(s[j] - centre) <= BAND_CENTS:
            j += 1
            centre = float(np.median(s[i:j]))
        pieces.append((i, j))
        i = j
    # 2. merge neighbours that are the same note cut in two
    merged: list[tuple[int, int]] = []
    for a, b in pieces:
        if merged:
            pa, pb = merged[-1]
            if abs(float(np.median(s[pa:pb])) - float(np.median(s[a:b]))) < MERGE_CENTS:
                merged[-1] = (pa, b)
                continue
        merged.append((a, b))
    # 3. keep the stable part of each piece, if it is long enough
    out: list[Segment] = []
    for a, b in merged:
        centre = float(np.median(s[a:b]))
        near = np.abs(s[a:b] - centre) <= CORE_CENTS
        edges = np.flatnonzero(np.diff(np.concatenate(([0], near.astype(np.int8), [0]))))
        best = max(zip(edges[0::2], edges[1::2]), key=lambda ab: ab[1] - ab[0], default=None)
        if best is None or best[1] - best[0] < min_frames:
            continue
        ca, cb = a + int(best[0]), a + int(best[1])
        out.append(Segment(ca, cb, centre_cents(raw[ca:cb], hop_s)))
    return out


def find_segments(c: np.ndarray, hop_s: float) -> list[Segment]:
    """Every stable note in a cents curve (NaN where unvoiced), in time order."""
    segments: list[Segment] = []
    for a, b in voiced_runs(c):
        if (b - a) * hop_s < MIN_NOTE_S:
            continue
        s = smooth_run(c[a:b], hop_s)
        segments.extend(Segment(seg.start + a, seg.end + a, seg.centre) for seg in _segment_run(s, c[a:b], hop_s))
    return segments


def to_notes(segments: list[Segment], hop_s: float, *, tonic_hz: float | None = None,
             degrees: list[int | None] | None = None, centres: list[float] | None = None) -> list[Note]:
    """Segments as contract Notes. ``centres`` (cents above REF_HZ) replaces each segment's own
    centre when given, e.g. the centre measured after retuning."""
    notes = []
    for k, seg in enumerate(segments):
        centre = seg.centre if centres is None else centres[k]
        if not math.isfinite(centre):
            continue
        hz = REF_HZ * 2.0 ** (centre / 1200.0)
        rel = None if tonic_hz is None else 1200.0 * math.log2(hz / tonic_hz)
        notes.append(Note(start_s=seg.start * hop_s, end_s=seg.end * hop_s, f0_hz=hz, cents=rel,
                          degree=None if degrees is None else degrees[k]))
    return notes


def segment_notes(pitch: PitchTrack, *, tonic_hz: float | None = None) -> list[Note]:
    """The stable notes of a pitch track. ``Note.cents`` is filled when ``tonic_hz`` is given;
    ``Note.degree`` stays empty here, because a degree needs a scale (``retune`` assigns it)."""
    if tonic_hz is not None and not (tonic_hz > 0 and math.isfinite(tonic_hz)):
        raise ValueError("tonic_hz must be a positive frequency")
    return to_notes(find_segments(cents_curve(pitch), pitch.hop_s), pitch.hop_s, tonic_hz=tonic_hz)
