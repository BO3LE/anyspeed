"""Resynthesis with the WORLD vocoder: change the pitch, keep the formants.

WORLD (Morise, Yokomori & Ozawa, 2016) splits a voice into three things: the pitch curve, a
smooth spectral envelope (the shape of the vocal tract, which holds the formants) and how noisy
each band is. Changing the first and leaving the other two alone moves the notes without
moving the formants, which is what stops a raised note from sounding like a smaller person.
A plain resampling pitch shift moves both together; ``naive_shift`` below does exactly that and
exists only so the tests can show the difference.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.signal import resample_poly

from anyspeed_contracts import PitchTrack

from .pitch import FMAX_HZ, FMIN_HZ, to_mono_float

__all__ = ["FRAME_S", "MIN_RATE", "WorldFrames", "analyse", "fit_length", "naive_shift", "resample", "shift_pitch",
           "synthesise", "track_on_grid"]

FRAME_S = 0.005              # WORLD's frame period
MIN_RATE = 16000             # below this the vocal is resampled up for WORLD and back afterwards


@dataclass
class WorldFrames:
    """A vocal taken apart by WORLD at ``sample_rate``. ``f0`` is 0 where unvoiced."""

    sample_rate: int
    f0: np.ndarray
    times: np.ndarray
    envelope: np.ndarray
    aperiodicity: np.ndarray
    n_samples: int


def resample(x: np.ndarray, rate_in: int, rate_out: int) -> np.ndarray:
    if rate_in == rate_out:
        return x
    g = math.gcd(int(rate_in), int(rate_out))
    return resample_poly(x, int(rate_out) // g, int(rate_in) // g)


def fit_length(y: np.ndarray, n: int) -> np.ndarray:
    """Cut or zero-pad to exactly ``n`` samples."""
    if len(y) >= n:
        return y[:n]
    return np.concatenate((y, np.zeros(n - len(y), dtype=y.dtype)))


def track_on_grid(pitch: PitchTrack, n_frames: int, frame_s: float = FRAME_S) -> np.ndarray:
    """A pitch track read off at ``n_frames`` times ``frame_s`` apart. Pitch is interpolated on a
    log scale between voiced frames; a time is voiced only if the track's nearest frame is."""
    f0 = np.asarray(pitch.f0_hz, dtype=np.float64)
    if len(f0) == 0:
        return np.zeros(n_frames)
    if abs(pitch.hop_s - frame_s) < 1e-9:
        out = np.zeros(n_frames)
        k = min(n_frames, len(f0))
        out[:k] = f0[:k]
        return out
    t = np.arange(n_frames) * frame_s
    nearest = np.clip(np.round(t / pitch.hop_s).astype(int), 0, len(f0) - 1)
    voiced = np.flatnonzero(f0 > 0)
    if len(voiced) == 0:
        return np.zeros(n_frames)
    logf = np.interp(t, voiced * pitch.hop_s, np.log(f0[voiced]))
    return np.where(f0[nearest] > 0, np.exp(logf), 0.0)


def analyse(x: np.ndarray, sample_rate: int, pitch: PitchTrack | None = None) -> WorldFrames:
    """Take a vocal apart. With ``pitch`` given, that curve is used (after WORLD's own refinement
    against the signal); otherwise WORLD's Harvest finds it."""
    import pyworld as pw

    x = np.ascontiguousarray(x, dtype=np.float64)
    if pitch is None:
        f0, times = pw.harvest(x, sample_rate, f0_floor=FMIN_HZ, f0_ceil=FMAX_HZ, frame_period=FRAME_S * 1000.0)
    else:
        n_frames = int(math.floor(len(x) / sample_rate / FRAME_S + 1e-9)) + 1
        times = np.arange(n_frames) * FRAME_S
        f0 = track_on_grid(pitch, n_frames)
    f0 = pw.stonemask(x, np.ascontiguousarray(f0), times, sample_rate)
    f0 = np.where((f0 >= FMIN_HZ) & (f0 <= FMAX_HZ * 1.2), f0, 0.0)
    # Both steps must use one frame size. Left to itself D4C sizes its frames for a 71 Hz floor and CheapTrick
    # for ours, and at 24, 48 and 96 kHz those differ, which WORLD's synthesis then refuses.
    fft_size = pw.get_cheaptrick_fft_size(sample_rate, FMIN_HZ)
    envelope = pw.cheaptrick(x, f0, times, sample_rate, f0_floor=FMIN_HZ)
    aperiodicity = pw.d4c(x, f0, times, sample_rate, fft_size=fft_size)
    return WorldFrames(int(sample_rate), f0, times, envelope, aperiodicity, len(x))


def synthesise(frames: WorldFrames, f0: np.ndarray | None = None) -> np.ndarray:
    """Put a vocal back together, with ``f0`` in place of its own pitch curve if given.
    The result has exactly the analysed number of samples."""
    import pyworld as pw

    curve = frames.f0 if f0 is None else np.where(frames.f0 > 0, f0, 0.0)
    y = pw.synthesize(np.ascontiguousarray(curve, dtype=np.float64), frames.envelope, frames.aperiodicity,
                      frames.sample_rate, FRAME_S * 1000.0)
    return fit_length(y, frames.n_samples)


def shift_pitch(vocal, sample_rate: int, shift_cents, *, pitch: PitchTrack | None = None) -> np.ndarray:
    """Move the pitch of a vocal by ``shift_cents`` (a number, or one value per 5 ms frame) and
    keep its formants. Returns float32 of the input's length and rate."""
    x = to_mono_float(vocal)
    rate = int(sample_rate)
    work = resample(x, rate, MIN_RATE) if rate < MIN_RATE else x
    frames = analyse(work, max(rate, MIN_RATE), pitch)
    shift = np.broadcast_to(np.asarray(shift_cents, dtype=np.float64), frames.f0.shape) if np.ndim(shift_cents) == 0 \
        else fit_length(np.asarray(shift_cents, dtype=np.float64), len(frames.f0))
    y = synthesise(frames, frames.f0 * 2.0 ** (shift / 1200.0))
    if rate < MIN_RATE:
        y = resample(y, MIN_RATE, rate)
    return fit_length(y, len(x)).astype(np.float32)


def naive_shift(vocal, sample_rate: int, shift_cents: float) -> np.ndarray:
    """The pitch shift that does NOT keep formants: play the vocal faster or slower. Pitch and
    formants move together and the length changes. Only for comparison in tests and reports."""
    x = to_mono_float(vocal)
    ratio = 2.0 ** (shift_cents / 1200.0)
    n_out = int(round(len(x) / ratio))
    positions = np.arange(n_out) * ratio
    return np.interp(positions, np.arange(len(x)), x).astype(np.float32)
