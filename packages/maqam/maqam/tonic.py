"""Tonic and mode detection: a pitch histogram matched against scale templates.

The notes of the vocal are folded into one octave and piled up, each weighted by how long it
is held. Every scale the source may be in (major, minor, the five maqamat) is slid around that
histogram in 5-cent steps; the best match of scale and position gives the mode and the tonic.
Two scales that share their notes (C major and A minor; Rast on C and Bayati on D) are told
apart by which notes carry the weight and by where phrases come to rest.

This is the step that most often needs a human: when it is wrong, every note is moved to the
wrong place. ``retune`` therefore always accepts a tonic from the caller.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from anyspeed_contracts import PitchTrack

from .notes import REF_HZ, Segment, cents_curve, find_segments
from .specs import SourceMode, ghammaz_degree, source_modes

__all__ = ["TonicEstimate", "analyse", "detect_tonic", "histogram"]

BIN_CENTS = 5.0
N_BINS = int(1200 / BIN_CENTS)
HIST_SIGMA = 20.0            # spread given to each note in the histogram
TEMPLATE_SIGMA = 25.0        # spread of each degree in a template
W_TONIC, W_SECOND_CENTRE, W_THIRD, W_OTHER = 1.0, 0.8, 0.6, 0.5
CADENCE_WEIGHT = 0.15        # how much "phrases end here" can add to a correlation of at most 1
PHRASE_GAP_S = 0.25          # a silence this long ends a phrase
CADENCE_CENTS = 35.0
MELODY_ABOVE_TONIC = 350.0   # the middle of a melody usually sits about this far above its tonic
MIN_MARGIN = 0.05            # the best tonic must beat every other tonic by this much
MIN_SCORE = 0.85             # and fit its scale this well. Set from the test vocals: melodies whose tonic was found
                             # scored 0.92 and above, a melody that never rests on its tonic 0.78 (docs/MAQAM_ENGINE.md, 4.6)


@dataclass(frozen=True)
class TonicEstimate:
    tonic_hz: float
    mode: str
    score: float                         # correlation with the template plus the cadence bonus
    runner_up: tuple[float, str, float]  # the best estimate with a different tonic pitch class: (Hz, mode, score)
    margin: float                        # score minus the runner-up's score; small means unsure

    @property
    def close_call(self) -> bool:
        """Another tonic fits almost as well."""
        return self.margin < MIN_MARGIN

    @property
    def poor_fit(self) -> bool:
        """The melody matches no scale closely at any tonic: typically it never rests on its tonic."""
        return self.score < MIN_SCORE

    @property
    def confident(self) -> bool:
        return not (self.close_call or self.poor_fit)


def _circular_gauss(sigma: float) -> np.ndarray:
    x = np.arange(N_BINS) * BIN_CENTS
    x = np.minimum(x, 1200.0 - x)
    g = np.exp(-0.5 * (x / sigma) ** 2)
    return g / g.sum()


def histogram(centres_cents: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Pitch-class histogram on a 5-cent grid, smoothed, summing to 1."""
    h = np.zeros(N_BINS)
    idx = np.round(np.mod(centres_cents, 1200.0) / BIN_CENTS).astype(int) % N_BINS
    np.add.at(h, idx, weights)
    h = np.real(np.fft.ifft(np.fft.fft(h) * np.fft.fft(_circular_gauss(HIST_SIGMA))))
    total = h.sum()
    return h / total if total > 0 else h


def _template(mode: SourceMode) -> np.ndarray:
    """Zero-mean, unit-norm template of a mode with its tonic at 0 cents."""
    if mode.id in ("major", "minor"):
        second_centre = 4                                    # the fifth
    else:
        second_centre = ghammaz_degree(mode.id)
    t = np.zeros(N_BINS)
    for i, c in enumerate(mode.degrees_cents):
        w = W_TONIC if i == 0 else W_SECOND_CENTRE if i == second_centre else W_THIRD if i == 2 else W_OTHER
        t[int(round(c / BIN_CENTS)) % N_BINS] += w
    t = np.real(np.fft.ifft(np.fft.fft(t) * np.fft.fft(_circular_gauss(TEMPLATE_SIGMA))))
    t -= t.mean()
    return t / (np.linalg.norm(t) + 1e-12)


def _cadence(segments: list[Segment], hop_s: float) -> np.ndarray:
    """For each candidate tonic position: the share of phrase endings that rest on it (0..1).
    The very last note counts double."""
    out = np.zeros(N_BINS)
    if not segments:
        return out
    finals: list[tuple[float, float]] = []
    for k, seg in enumerate(segments):
        last = k == len(segments) - 1
        if last or (segments[k + 1].start - seg.end) * hop_s >= PHRASE_GAP_S:
            finals.append((seg.centre, 2.0 if last else 1.0))
    grid = np.arange(N_BINS) * BIN_CENTS
    total = sum(w for _, w in finals)
    for centre, w in finals:
        d = np.abs(np.mod(centre - grid + 600.0, 1200.0) - 600.0)
        out += (w / total) * (d <= CADENCE_CENTS)
    return out


def analyse(pitch: PitchTrack, *, segments: list[Segment] | None = None, tonic_hz: float | None = None,
            modes: tuple[str, ...] | None = None) -> TonicEstimate:
    """Tonic and mode of a pitch track. With ``tonic_hz`` given, only the mode is searched for
    (and the tonic that comes back is the one given)."""
    c = cents_curve(pitch)
    hop = pitch.hop_s
    if segments is None:
        segments = find_segments(c, hop)
    if segments:
        centres = np.array([s.centre for s in segments])
        weights = np.array([(s.end - s.start) * hop for s in segments])
    else:                                                    # nothing held still: fall back to the frames
        centres = c[np.isfinite(c)]
        weights = np.full(len(centres), hop)
    if len(centres) == 0:
        raise ValueError("no pitched sound in this track: a tonic cannot be found")
    h = histogram(centres, weights)
    h0 = h - h.mean()
    h0 = h0 / (np.linalg.norm(h0) + 1e-12)
    cadence = _cadence(segments, hop)
    table = source_modes()
    wanted = tuple(table) if modes is None else modes
    scores = np.zeros((len(wanted), N_BINS))
    for m, mode_id in enumerate(wanted):
        t = _template(table[mode_id])
        # correlation of the histogram with the template shifted to every tonic position at once
        scores[m] = np.real(np.fft.ifft(np.fft.fft(h0) * np.conj(np.fft.fft(t)))) + CADENCE_WEIGHT * cadence

    median_cents = float(np.sum(centres * weights) / np.sum(weights))

    def to_hz(position_cents: float) -> float:
        octave = round((median_cents - MELODY_ABOVE_TONIC - position_cents) / 1200.0)
        return REF_HZ * 2.0 ** ((position_cents + 1200.0 * octave) / 1200.0)

    if tonic_hz is not None:
        if not (tonic_hz > 0 and math.isfinite(tonic_hz)):
            raise ValueError("tonic_hz must be a positive frequency")
        b = int(round(np.mod(1200.0 * math.log2(tonic_hz / REF_HZ), 1200.0) / BIN_CENTS)) % N_BINS
        order = np.argsort(scores[:, b])[::-1]
        best = wanted[order[0]]
        second = order[1] if len(order) > 1 else order[0]
        s0, s1 = float(scores[order[0], b]), float(scores[second, b])
        return TonicEstimate(float(tonic_hz), best, s0, (float(tonic_hz), wanted[second], s1), s0 - s1)

    m, b = np.unravel_index(int(np.argmax(scores)), scores.shape)
    # refine the position between grid points with a parabola through the peak
    y0, y1, y2 = scores[m, (b - 1) % N_BINS], scores[m, b], scores[m, (b + 1) % N_BINS]
    denom = y0 - 2.0 * y1 + y2
    frac = 0.5 * (y0 - y2) / denom if denom < -1e-12 else 0.0
    position = (b + float(np.clip(frac, -0.5, 0.5))) * BIN_CENTS
    # the runner-up: the best score whose tonic is a different pitch class (more than 50 cents away)
    away = np.abs(np.mod(np.arange(N_BINS) * BIN_CENTS - position + 600.0, 1200.0) - 600.0) > 50.0
    masked = np.where(away[None, :], scores, -np.inf)
    rm, rb = np.unravel_index(int(np.argmax(masked)), masked.shape)
    best_score = float(scores[m, b])
    runner = (to_hz(rb * BIN_CENTS), wanted[rm], float(scores[rm, rb]))
    return TonicEstimate(to_hz(position), wanted[m], best_score, runner, best_score - runner[2])


def detect_tonic(pitch: PitchTrack) -> tuple[float, str]:
    """(tonic in Hz, source mode) of a vocal's pitch track. The mode is ``major``, ``minor`` or a maqam id."""
    estimate = analyse(pitch)
    return estimate.tonic_hz, estimate.mode
