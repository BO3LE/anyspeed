"""Pitch extraction: vocal -> PitchTrack.

Two estimators, neither of which needs a download:

- ``world``: WORLD's Harvest, refined by StoneMask (through ``pyworld``). The default when
  pyworld can be imported.
- ``yin``: the YIN method (de Cheveigné & Kawahara, 2002), written here in NumPy. Used when
  pyworld is missing, and as an independent second opinion in the evaluation.

Both return the same thing: a pitch value every ``hop_s`` seconds, 0 where unvoiced, and the
level of each frame.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import resample_poly

from anyspeed_contracts import PitchTrack

__all__ = ["FMIN_HZ", "FMAX_HZ", "available_methods", "estimate", "frame_count", "frame_rms", "to_mono_float"]

FMIN_HZ = 65.0      # just below C2; keeps WORLD's FFT at 2048 points at 44.1 kHz
FMAX_HZ = 1100.0    # just above C6

_YIN_RATE = 22050           # YIN runs at or below this rate
_YIN_WINDOW_S = 0.030       # integration window
_YIN_THRESHOLD = 0.15       # absolute threshold on the normalised difference function
_YIN_VOICED_BELOW = 0.35    # a frame whose best dip is above this is unvoiced
_YIN_NEAR_BEST = 0.04       # a dip this close to the deepest one counts as the period
_SILENCE_RMS = 1e-4         # about -80 dBFS: below this a frame is never voiced


def to_mono_float(vocal) -> np.ndarray:
    """A float64 mono copy of ``vocal`` (a 2-D array is averaged over its shorter axis)."""
    x = np.asarray(vocal, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=0 if x.shape[0] < x.shape[1] else 1)
    if x.ndim != 1:
        raise ValueError("a vocal is a mono array of samples")
    if not np.all(np.isfinite(x)):
        raise ValueError("the vocal holds NaN or infinite samples")
    return np.ascontiguousarray(x)


def frame_count(n_samples: int, sample_rate: int, hop_s: float) -> int:
    """Frames for ``n_samples``: frame ``i`` sits at ``i * hop_s`` (WORLD's convention)."""
    return int(math.floor(n_samples / sample_rate / hop_s + 1e-9)) + 1


def frame_rms(x: np.ndarray, sample_rate: int, hop_s: float, n_frames: int) -> np.ndarray:
    """Root-mean-square level of the two hops centred on each frame, clipped to 0..1."""
    hop = hop_s * sample_rate
    half = max(1, int(round(hop)))
    csum = np.concatenate(([0.0], np.cumsum(x * x)))
    centres = np.round(np.arange(n_frames) * hop).astype(int)
    lo = np.clip(centres - half, 0, len(x))
    hi = np.clip(centres + half, 0, len(x))
    width = np.maximum(hi - lo, 1)
    return np.clip(np.sqrt((csum[hi] - csum[lo]) / width), 0.0, 1.0)


def available_methods() -> tuple[str, ...]:
    try:
        import pyworld  # noqa: F401
    except ImportError:
        return ("yin",)
    return ("world", "yin")


def _world(x: np.ndarray, sample_rate: int, hop_s: float, n_frames: int) -> np.ndarray:
    import pyworld as pw

    f0, t = pw.harvest(x, sample_rate, f0_floor=FMIN_HZ, f0_ceil=FMAX_HZ, frame_period=hop_s * 1000.0)
    f0 = pw.stonemask(x, f0, t, sample_rate)
    f0 = np.where((f0 >= FMIN_HZ * 0.9) & (f0 <= FMAX_HZ * 1.1), f0, 0.0)
    out = np.zeros(n_frames)
    n = min(n_frames, len(f0))
    out[:n] = f0[:n]
    return out


def _yin(x: np.ndarray, sample_rate: int, hop_s: float, n_frames: int) -> np.ndarray:
    # Work at a reduced rate: the lag resolution after parabolic interpolation is still well
    # under a cent, and the transforms are a quarter of the size.
    decim = max(1, int(sample_rate // _YIN_RATE))
    if decim > 1:
        x = resample_poly(x, 1, decim)
    rate = sample_rate / decim
    window = int(round(_YIN_WINDOW_S * rate))
    tau_max = int(math.ceil(rate / FMIN_HZ)) + 2
    tau_min = max(2, int(math.floor(rate / FMAX_HZ)))
    span = window + tau_max
    nfft = 1 << int(math.ceil(math.log2(span + window)))
    centres = np.round(np.arange(n_frames) * hop_s * rate).astype(int)
    # The samples a lag tau compares span window + tau; centre that on the frame time for a
    # typical sung pitch (200 Hz), so the curve is not late or early by more than a few ms.
    lead = int(round((window + rate / 200.0) / 2.0))
    padded = np.concatenate((np.zeros(lead), x, np.zeros(span)))
    f0 = np.zeros(n_frames)
    taus = np.arange(tau_max + 1)
    for start in range(0, n_frames, 512):                     # batches keep memory flat
        idx = centres[start:start + 512, None] + np.arange(span)[None, :]
        frames = padded[idx]
        # d(tau) = sum_j (x[j] - x[j + tau])^2 over j < window, from one correlation and two energies
        head = frames[:, :window]
        corr = np.fft.irfft(np.fft.rfft(frames, nfft) * np.conj(np.fft.rfft(head, nfft)), nfft)[:, :tau_max + 1]
        csum = np.concatenate((np.zeros((len(frames), 1)), np.cumsum(frames * frames, axis=1)), axis=1)
        energy_tau = csum[:, taus + window] - csum[:, taus]
        diff = np.maximum(energy_tau[:, :1] + energy_tau - 2.0 * corr, 0.0)
        # cumulative-mean-normalised difference
        running = np.cumsum(diff[:, 1:], axis=1)
        cmnd = np.ones_like(diff)
        cmnd[:, 1:] = diff[:, 1:] * taus[1:] / np.maximum(running, 1e-12)
        level = np.sqrt(energy_tau[:, 0] / window)
        for k in range(len(frames)):
            if level[k] < _SILENCE_RMS:
                continue
            d = cmnd[k]
            best = float(np.min(d[tau_min:tau_max]))
            if best > _YIN_VOICED_BELOW:
                continue
            # The first dip that is nearly as deep as the deepest one. Plain YIN takes the first
            # dip under a fixed threshold, which lands on half the period when a formant sits on
            # the second harmonic (a soprano's "a"); the true period is always the deepest dip
            # or within a hair of it, and its multiples come later.
            below = np.flatnonzero(d[tau_min:tau_max] <= min(best + _YIN_NEAR_BEST, max(best, _YIN_THRESHOLD)))
            tau = int(below[0]) + tau_min
            while tau + 1 < tau_max and d[tau + 1] < d[tau]:          # walk down to the dip's floor
                tau += 1
            if 1 <= tau < tau_max:
                a, b, c = d[tau - 1], d[tau], d[tau + 1]
                denom = a - 2.0 * b + c
                shift = 0.5 * (a - c) / denom if denom > 1e-12 else 0.0
                period = tau + float(np.clip(shift, -1.0, 1.0))
            else:
                period = float(tau)
            f0[start + k] = rate / period
    f0 = np.where((f0 >= FMIN_HZ) & (f0 <= FMAX_HZ), f0, 0.0)
    return f0


def estimate(vocal, sample_rate: int, *, hop_s: float = 0.01, method: str = "auto") -> PitchTrack:
    """Pitch curve of a mono vocal. ``method``: ``world``, ``yin`` or ``auto`` (WORLD if installed)."""
    if not (isinstance(sample_rate, (int, np.integer)) and sample_rate >= 8000):
        raise ValueError("sample_rate must be an integer of at least 8000 Hz")
    if not (0.001 <= hop_s <= 0.05):
        raise ValueError("hop_s must lie between 1 ms and 50 ms")
    x = to_mono_float(vocal)
    n_frames = frame_count(len(x), int(sample_rate), hop_s)
    if method == "auto":
        method = available_methods()[0]
    rms = frame_rms(x, int(sample_rate), hop_s, n_frames)
    if len(x) < int(0.05 * sample_rate) or float(np.max(np.abs(x), initial=0.0)) < _SILENCE_RMS:
        f0 = np.zeros(n_frames)
    elif method == "world":
        f0 = _world(x, int(sample_rate), hop_s, n_frames)
    elif method == "yin":
        f0 = _yin(x, int(sample_rate), hop_s, n_frames)
    else:
        raise ValueError(f"unknown pitch method {method!r}; known: world, yin, auto")
    f0 = np.where(rms >= _SILENCE_RMS, f0, 0.0)
    return PitchTrack(hop_s=float(hop_s), f0_hz=tuple(float(v) for v in f0), rms=tuple(float(v) for v in rms))
