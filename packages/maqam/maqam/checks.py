"""Measurements that check the engine from outside.

Everything here looks at audio with tools the retuner did not use to make it: the pitch is read
with YIN (the engine works with WORLD's estimator), note positions come from what the test
voice was told to sing (not from the engine's own segmentation), and the spectral envelope is
read off the harmonics of a short-time spectrum (not from WORLD's envelope).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from anyspeed_contracts import MaqamSpec

from . import notes as notes_mod
from . import pitch as pitch_mod
from .synth import Truth

__all__ = ["NoteScore", "Score", "deviation_match", "envelope_db", "envelope_shift_cents", "score_against_truth", "tracker_error",
           "truth_targets"]

HOP_S = 0.005
EDGE_S = 0.01                # kept clear of each end of a true note, on top of half its glide


@dataclass(frozen=True)
class NoteScore:
    index: int
    start_s: float
    dur_s: float
    target_cents: float       # above the true tonic
    measured_cents: float     # above the true tonic; NaN if the note could not be measured
    error_cents: float


@dataclass(frozen=True)
class Score:
    notes: tuple[NoteScore, ...]

    @property
    def measured(self) -> tuple[NoteScore, ...]:
        return tuple(n for n in self.notes if math.isfinite(n.error_cents))

    def within(self, cents: float = 15.0, *, min_dur_s: float = 0.0, max_dur_s: float = math.inf) -> float | None:
        chosen = [n for n in self.measured if min_dur_s <= n.dur_s < max_dur_s]
        return float(np.mean([abs(n.error_cents) <= cents for n in chosen])) if chosen else None

    def count(self, *, min_dur_s: float = 0.0, max_dur_s: float = math.inf) -> int:
        return sum(1 for n in self.measured if min_dur_s <= n.dur_s < max_dur_s)

    @property
    def median_abs_error(self) -> float | None:
        return float(np.median([abs(n.error_cents) for n in self.measured])) if self.measured else None


def _curve_above(audio: np.ndarray, sample_rate: int, tonic_hz: float, method: str) -> np.ndarray:
    track = pitch_mod.estimate(audio, sample_rate, hop_s=HOP_S, method=method)
    curve = notes_mod.cents_curve(track)
    return curve + 1200.0 * math.log2(notes_mod.REF_HZ / tonic_hz)


def _true_spans(truth: Truth) -> list[tuple[int, int]]:
    """Frames of the held part of each true note: the note without its glides and its release."""
    spans = []
    ns = truth.notes
    for i, n in enumerate(ns):
        glide_in = min(truth.voice.glide_s, 0.6 * n.dur_s, 0.6 * ns[i - 1].dur_s) if (i > 0 and n.tied) else 0.0
        tied_next = i + 1 < len(ns) and ns[i + 1].tied
        glide_out = min(truth.voice.glide_s, 0.6 * n.dur_s, 0.6 * ns[i + 1].dur_s) if tied_next else 0.0
        a = n.start_s + (glide_in / 2 + EDGE_S if n.tied and i > 0 else 0.07)       # a note after a silence scoops for 50 ms
        b = n.end_s - (glide_out / 2 + EDGE_S if tied_next else 0.10)                # and one before a silence fades for 60 ms
        spans.append((int(math.ceil(a / HOP_S)), int(math.floor(b / HOP_S))))
    return spans


def score_against_truth(audio: np.ndarray, sample_rate: int, truth: Truth, targets_cents: list[float], *, method: str = "yin") -> Score:
    """How far each true note of ``audio`` lies from ``targets_cents`` (cents above the true tonic).

    For a retuned vocal the targets are the maqam's degrees; for the untouched source they are
    the centres that were sung, which measures the measuring itself."""
    curve = _curve_above(audio, sample_rate, truth.tonic_hz, method)
    out = []
    for i, ((a, b), n, target) in enumerate(zip(_true_spans(truth), truth.notes, targets_cents)):
        part = curve[a:min(b, len(curve))] if b - a >= 4 else np.array([])
        if len(part) >= 4 and np.isfinite(part).mean() >= 0.7:
            # an octave slip of the checking tracker is not an intonation error of the engine
            centre = notes_mod.centre_cents(part, HOP_S)
            centre -= 1200.0 * round((centre - target) / 1200.0)
            out.append(NoteScore(i, n.start_s, n.dur_s, target, centre, centre - target))
        else:
            out.append(NoteScore(i, n.start_s, n.dur_s, target, float("nan"), float("nan")))
    return Score(tuple(out))


def truth_targets(truth: Truth, spec: MaqamSpec) -> list[float]:
    """Where each true note should land in ``spec``: same degree, same octave."""
    targets = []
    for n in truth.notes:
        if n.degree is None:
            raise ValueError("this melody does not say which degree each note is")
        source_scale_cents = n.cents                       # the intended source pitch
        # the octave is the one whose target lies nearest to where the note was written
        base = spec.degrees_cents[n.degree]
        octave = round((source_scale_cents - base) / 1200.0)
        targets.append(1200.0 * octave + base)
    return targets


def tracker_error(audio: np.ndarray, truth: Truth, *, method: str) -> dict:
    """Error of a pitch estimator against the pitch the test voice really had."""
    track = pitch_mod.estimate(audio, truth.sample_rate, hop_s=HOP_S, method=method)
    f = np.asarray(track.f0_hz)
    step = HOP_S / truth.hop_s
    ref = truth.f0_hz[np.minimum(np.round(np.arange(len(f)) * step).astype(int), len(truth.f0_hz) - 1)]
    both = (f > 0) & (ref > 0)
    err = np.abs(1200.0 * np.log2(f[both] / ref[both])) if both.any() else np.array([np.nan])
    return {"method": method, "median_abs_cents": float(np.median(err)), "p95_abs_cents": float(np.percentile(err, 95)),
            "within_5_cents": float(np.mean(err < 5.0)), "gross_over_50_cents": float(np.mean(err > 50.0)),
            "voiced_found": float(both.sum() / max(1, (ref > 0).sum()))}


def deviation_match(before: np.ndarray, after: np.ndarray, segments: list[notes_mod.Segment]) -> dict:
    """Is the movement inside each note (vibrato, drift, ornament) the same before and after?

    ``before`` and ``after`` are cents curves on the same frames. Inside every note the note's own
    middle is removed from both; what is left is compared. ``extent_ratio`` near 1 and ``correlation``
    near 1 mean the vibrato came through unchanged."""
    a_all, b_all = [], []
    for seg in segments:
        a, b = before[seg.start:seg.end], after[seg.start:min(seg.end, len(after))]
        k = min(len(a), len(b))
        ok = np.isfinite(a[:k]) & np.isfinite(b[:k])
        if ok.sum() < 8:
            continue
        # around each note's own middle, with the checking tracker's octave slips folded away
        da = np.mod(a[:k][ok] - np.median(a[:k][ok]) + 600.0, 1200.0) - 600.0
        db = np.mod(b[:k][ok] - np.median(b[:k][ok]) + 600.0, 1200.0) - 600.0
        a_all.append(da - np.mean(da))
        b_all.append(db - np.mean(db))
    if not a_all:
        return {"frames": 0, "correlation": None, "extent_ratio": None, "rms_difference_cents": None}
    a_cat, b_cat = np.concatenate(a_all), np.concatenate(b_all)
    sa, sb = float(np.std(a_cat)), float(np.std(b_cat))
    return {"frames": int(len(a_cat)), "correlation": float(np.corrcoef(a_cat, b_cat)[0, 1]) if sa > 0 and sb > 0 else None,
            "extent_ratio": sb / sa if sa > 0 else None, "rms_difference_cents": float(np.sqrt(np.mean((a_cat - b_cat) ** 2)))}


# ---------------------------------------------------------------- spectral envelope

_ENV_GRID_HZ = np.geomspace(250.0, 5000.0, 260)            # about 20 cents apart
ENVELOPE_FLOOR_DB = 45.0                                    # envelopes are compared down to this far below their peak


def envelope_db(audio: np.ndarray, sample_rate: int, *, method: str = "yin") -> np.ndarray:
    """Average spectral envelope of a voiced sound on ``_ENV_GRID_HZ``, in dB.

    In each frame (40 ms, or eight pitch periods if that is longer, so that neighbouring harmonics
    of a low voice do not run into each other) the level of every harmonic is read from the
    spectrum at the multiples of that frame's pitch, and a line is drawn through them; frames are
    then averaged. The envelope is sampled only where the harmonics happen to be. With several
    harmonics to each formant, two versions of a vowel at different pitches give the same curve
    when their formants are in the same place. When the pitch is near the first formant (the
    vowel "u" from a tenor upwards, most soprano vowels) there are too few harmonics for that,
    and the curve changes with the pitch even though the formants do not; ``scripts/evaluate.py``
    measures a control beside every case to say where that happens."""
    x = pitch_mod.to_mono_float(audio)
    track = pitch_mod.estimate(x, sample_rate, hop_s=0.01, method=method)
    f0 = np.asarray(track.f0_hz)
    if not np.any(f0 > 0):
        raise ValueError("no voiced frames to take an envelope from")
    win = int(round(max(0.04, 8.0 / float(np.median(f0[f0 > 0]))) * sample_rate))
    nfft = 1 << int(math.ceil(math.log2(win * 4)))
    window = np.hanning(win)
    freqs = np.fft.rfftfreq(nfft, 1.0 / sample_rate)
    rows = []
    for i, f in enumerate(f0):
        centre = int(round(i * 0.01 * sample_rate))
        a = centre - win // 2
        if f <= 0 or a < 0 or a + win > len(x):
            continue
        mag = np.abs(np.fft.rfft(x[a:a + win] * window, nfft))
        ks = np.arange(1, int(min(5200.0, 0.45 * sample_rate) / f) + 1)
        if len(ks) < 4:
            continue
        half = max(1, int(round(0.25 * f / (sample_rate / nfft))))
        idx = np.round(ks * f / (sample_rate / nfft)).astype(int)
        peaks = np.array([mag[max(0, j - half):j + half + 1].max() for j in idx])
        rows.append(np.interp(np.log(_ENV_GRID_HZ), np.log(freqs[idx]), 20.0 * np.log10(peaks + 1e-12)))
    if not rows:
        raise ValueError("no voiced frames to take an envelope from")
    return np.mean(rows, axis=0)


def envelope_shift_cents(reference: np.ndarray, other: np.ndarray, sample_rate: int, *, search_cents: float = 300.0) -> dict:
    """How far the spectral envelope of ``other`` is slid along the frequency axis relative to
    ``reference`` (positive: formants moved up), and how different the two envelopes are once
    their overall level is matched. 0 cents means the formants stayed where they were."""
    ea, eb = envelope_db(reference, sample_rate), envelope_db(other, sample_rate)
    step = 1200.0 * math.log2(_ENV_GRID_HZ[1] / _ENV_GRID_HZ[0])
    # Compare only up to where the voice still has something: above the last point within
    # ENVELOPE_FLOOR_DB of the envelope's peak there is nothing but the noise floor, and a
    # vocoder's floor differs from the original's without anyone hearing it.
    top = int(np.flatnonzero(ea >= ea.max() - ENVELOPE_FLOOR_DB)[-1]) + 1
    ea, eb = ea[:top], eb[:top]
    x = np.arange(len(ea))

    def flat(e: np.ndarray) -> np.ndarray:                 # remove level and tilt, keep the formant bumps
        return e - np.polyval(np.polyfit(x, e, 1), x)

    fa, fb = flat(ea), flat(eb)
    max_lag = int(round(search_cents / step))
    best = (-np.inf, 0.0)
    scores = []
    for lag in range(-max_lag, max_lag + 1):
        a = fa[max(0, -lag):len(fa) - max(0, lag)]
        b = fb[max(0, lag):len(fb) - max(0, -lag)]
        r = float(np.corrcoef(a, b)[0, 1])
        scores.append(r)
        if r > best[0]:
            best = (r, lag * step)
    # refine between grid points
    k = int(np.argmax(scores))
    lag_cents = best[1]
    if 0 < k < len(scores) - 1:
        y0, y1, y2 = scores[k - 1], scores[k], scores[k + 1]
        denom = y0 - 2 * y1 + y2
        if denom < -1e-12:
            lag_cents += step * 0.5 * (y0 - y2) / denom
    level = float(np.mean(eb - ea))
    return {"shift_cents": float(lag_cents), "correlation_at_shift": best[0],
            "rms_difference_db": float(np.sqrt(np.mean((eb - ea - level) ** 2)))}
