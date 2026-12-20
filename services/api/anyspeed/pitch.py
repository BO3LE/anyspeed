"""Pitch-offset estimate for a clip that PeakNetFP has already located in a track.

PeakNetFP gives the track and the playback speed (the slope of the matching
line) but no pitch. A pitch shift of ``n`` semitones moves every spectral line
by the same factor ``2**(n/12)``, which is a plain *translation* on a
log-frequency axis. So once we know which stretch of which song the clip covers,
the shift can be read off by sliding one long-term log-frequency spectrum along
the other and taking the best lag:

1. ``log_spectrum_frames`` - short-time spectra resampled onto a log-frequency
   axis (150 Hz - 3 kHz, quarter-semitone bins), loudness-normalised.
2. ``profile`` - their mean over a stretch of audio, with the broad spectral
   envelope removed so the harmonic fine structure is what gets compared.
3. ``best_shift`` - Pearson correlation over lags of +-8 semitones, refined to a
   fraction of a bin with a parabola through the peak.

A tempo change that keeps the pitch (Signalsmith, SoX ``tempo``) leaves the
long-term spectrum alone, which is why averaging over the aligned stretch works
at any speed. NumPy only, like the rest of the API.
"""

from __future__ import annotations

import numpy as np

from . import SAMPLE_RATE
from .dsp import stft_magnitude

N_FFT = 2048
FMIN_HZ = 150.0
FMAX_HZ = 3000.0
BINS_PER_SEMITONE = 4
N_BINS = int(np.ceil(12 * BINS_PER_SEMITONE * np.log2(FMAX_HZ / FMIN_HZ)))   # 208
ENVELOPE_BINS = 12 * BINS_PER_SEMITONE * 2        # envelope = 2-octave moving average
REFERENCE_HOP_S = 1.0                             # spacing of the stored reference frames
QUERY_HOP_S = 0.25                                # query frames are denser: it is only one clip
MAX_SHIFT_ST = 8.0
# Below this correlation the best lag is not distinguishable from chance: report no estimate.
MIN_CORRELATION = 0.05

_FREQS = FMIN_HZ * 2.0 ** (np.arange(N_BINS) / (12.0 * BINS_PER_SEMITONE))
_FFT_POS = _FREQS / (SAMPLE_RATE / N_FFT)         # fractional FFT-bin position of each log bin
_LO = np.floor(_FFT_POS).astype(int)
_FRAC = (_FFT_POS - _LO).astype(np.float32)


def log_spectrum_frames(x: np.ndarray, hop_s: float) -> np.ndarray:
    """Per-frame log-frequency spectra, shape (n_frames, N_BINS); frame k is centred on k * hop_s."""
    hop = max(1, int(round(hop_s * SAMPLE_RATE)))
    mag = stft_magnitude(np.asarray(x, dtype=np.float32), n_fft=N_FFT, hop=hop, center=True)
    if mag.shape[0] == 0:
        return np.zeros((0, N_BINS), dtype=np.float32)
    spec = mag[:, _LO] * (1.0 - _FRAC) + mag[:, _LO + 1] * _FRAC
    spec = spec / (spec.mean(axis=1, keepdims=True) + 1e-9)       # loudness-independent
    return np.log1p(4.0 * spec).astype(np.float32)


def _moving_mean(v: np.ndarray, width: int) -> np.ndarray:
    kernel = np.ones(width)
    return np.convolve(v, kernel, mode="same") / np.convolve(np.ones_like(v), kernel, mode="same")


def profile(frames: np.ndarray) -> np.ndarray | None:
    """Mean of ``frames`` with the envelope removed and unit variance; None if there is nothing to average."""
    if frames.shape[0] == 0:
        return None
    mean = frames.astype(np.float64).mean(axis=0)
    flat = mean - _moving_mean(mean, ENVELOPE_BINS)
    sd = flat.std()
    return None if sd < 1e-9 else flat / sd


def best_shift(query: np.ndarray, reference: np.ndarray, max_shift_st: float = MAX_SHIFT_ST) -> tuple[float, float]:
    """(shift in semitones, correlation at the peak). Positive: the query is higher than the reference."""
    reach = int(round(max_shift_st * BINS_PER_SEMITONE))
    lags = np.arange(-reach, reach + 1)
    corr = np.full(len(lags), -1.0)
    for i, s in enumerate(lags):
        # query[k] ~ reference[k - s]
        a = query[s:] if s >= 0 else query[: N_BINS + s]
        b = reference[: N_BINS - s] if s >= 0 else reference[-s:]
        a = a - a.mean()
        b = b - b.mean()
        denom = np.sqrt((a * a).sum() * (b * b).sum())
        corr[i] = (a * b).sum() / denom if denom > 1e-12 else -1.0
    k = int(np.argmax(corr))
    shift = float(lags[k])
    if 0 < k < len(lags) - 1:                                      # parabolic refinement
        y0, y1, y2 = corr[k - 1], corr[k], corr[k + 1]
        curve = y0 - 2.0 * y1 + y2
        if curve < -1e-12:
            shift += float(np.clip(0.5 * (y0 - y2) / curve, -0.5, 0.5))
    return shift / BINS_PER_SEMITONE, float(corr[k])


class PitchProfiles:
    """Stored per-track reference frames + the estimator that uses them."""

    def __init__(self, frames: np.ndarray, n_frames: np.ndarray):
        self.frames = frames                       # (tracks, max_frames, N_BINS) float16
        self.n_frames = n_frames.astype(int)       # valid frames per track
        self.n_tracks = int(frames.shape[0])

    @classmethod
    def build(cls, tracks: list[np.ndarray]) -> "PitchProfiles":
        per_track = [log_spectrum_frames(x, REFERENCE_HOP_S) for x in tracks]
        n = np.array([f.shape[0] for f in per_track])
        out = np.zeros((len(tracks), int(n.max()), N_BINS), dtype=np.float16)
        for i, f in enumerate(per_track):
            out[i, : f.shape[0]] = f
        return cls(out, n)

    def save(self, path: str) -> None:
        np.savez_compressed(path, frames=self.frames, n_frames=self.n_frames, bins_per_semitone=BINS_PER_SEMITONE,
                            fmin_hz=FMIN_HZ, hop_s=REFERENCE_HOP_S)

    @classmethod
    def load(cls, path: str) -> "PitchProfiles":
        z = np.load(path)
        if int(z["bins_per_semitone"]) != BINS_PER_SEMITONE or float(z["fmin_hz"]) != FMIN_HZ or float(z["hop_s"]) != REFERENCE_HOP_S:
            raise RuntimeError("pitch_profiles.npz was built with other settings - rebuild with pipeline/build_pitch_profiles.py")
        return cls(z["frames"], z["n_frames"])

    def reference(self, track: int, t0_s: float, t1_s: float) -> np.ndarray | None:
        """Profile of the stored frames whose centre lies in [t0_s, t1_s] (nearest frame if none does)."""
        n = int(self.n_frames[track])
        if n == 0:
            return None
        lo, hi = sorted((t0_s, t1_s))
        k0 = int(np.ceil(lo / REFERENCE_HOP_S - 1e-9))
        k1 = int(np.floor(hi / REFERENCE_HOP_S + 1e-9))
        k0, k1 = max(0, k0), min(n - 1, k1)
        if k1 < k0:
            k0 = k1 = int(np.clip(round((lo + hi) / 2.0 / REFERENCE_HOP_S), 0, n - 1))
        return profile(self.frames[track, k0 : k1 + 1].astype(np.float32))

    def estimate(self, query: np.ndarray, track: int, t0_s: float, t1_s: float) -> float | None:
        """Pitch offset of ``query`` against track ``track`` over song time [t0_s, t1_s], in semitones."""
        ref = self.reference(track, t0_s, t1_s)
        q = profile(log_spectrum_frames(query, QUERY_HOP_S))
        if ref is None or q is None:
            return None
        shift, corr = best_shift(q, ref)
        return shift if corr >= MIN_CORRELATION else None
