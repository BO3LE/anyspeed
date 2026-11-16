"""PeakNetFP front end: audio -> 1 s segments -> mel-spectrogram -> spectral peaks.

Adapted from the PeakNetFP authors' code (CC BY-NC-SA 4.0):
``model/fp/melspec/melspectrogram.py`` and the peak functions of
``model/trainer.py``. Constants come from their ``config/peaknetfp.yaml``.

Pipeline for every 1-second segment (8000 samples):

1. zero-pad 512 samples each side, STFT (1024-point periodic Hann, hop 256) -> 32 frames
2. mel filterbank on the *magnitude* spectrogram: 256 bands, 300-4000 Hz
3. dB relative to the segment's own maximum, clipped to an 80 dB range, mapped to [0, 1]
4. peaks = cells equal to the maximum of their 3x3 neighbourhood (and not at the floor)
5. keep the 256 strongest, ordered by amplitude; tile if there are fewer
6. each peak is a point (frequency/255, time/31, amplitude)
"""

from __future__ import annotations

import math

import numpy as np

from ..dsp import frame_signal, hann_periodic, max_filter_2d, mel_center_frequencies, mel_filterbank

FS = 8000
SEGMENT = 8000            # MODEL.DUR = 1 s
SEGMENT_HOP = 4000        # MODEL.HOP = 0.5 s
N_FFT = 1024              # MODEL.STFT_WIN
STFT_HOP = 256            # MODEL.STFT_HOP
N_MELS = 256              # MODEL.N_MELS
F_MIN = 300.0
F_MAX = 4000.0
AMIN = 1e-5
DYNAMIC_RANGE = 80.0
NPEAKS = 256              # PREPROCESSING.NPEAKS
N_FRAMES = SEGMENT // STFT_HOP + 1    # 32

_WINDOW = hann_periodic(N_FFT)
_MEL_FB_T = np.ascontiguousarray(mel_filterbank(FS, N_FFT, N_MELS, F_MIN, F_MAX).T)   # (513, 256)
_LN10 = np.float32(math.log(10))
MEL_HZ = mel_center_frequencies(N_MELS, F_MIN, F_MAX)        # centre frequency of each band, for plots


def segment_audio(x: np.ndarray, hop: int = SEGMENT_HOP) -> np.ndarray:
    """Cut a clip into 1 s segments. Shape (n_segments, 8000), float32.

    Same rule as the authors' ``get_fns_seg_list``: a clip no longer than one
    segment gives a single zero-padded segment; otherwise only full segments
    are kept.
    """
    x = np.asarray(x, dtype=np.float32)
    if len(x) <= SEGMENT:
        seg = np.zeros((1, SEGMENT), dtype=np.float32)
        seg[0, : len(x)] = x
        return seg
    n = (len(x) - SEGMENT) // hop + 1
    idx = np.arange(SEGMENT)[None, :] + hop * np.arange(n)[:, None]
    return x[idx]


def melspectrogram(segments: np.ndarray) -> np.ndarray:
    """Normalised log-mel spectrogram. (B, 8000) -> (B, 256 mel bands, 32 frames) in [0, 1]."""
    segments = np.asarray(segments, dtype=np.float32)
    b = segments.shape[0]
    pad = N_FFT // 2
    padded = np.zeros((b, SEGMENT + 2 * pad), dtype=np.float32)
    padded[:, pad : pad + SEGMENT] = segments

    idx = np.arange(N_FFT)[None, :] + STFT_HOP * np.arange(N_FRAMES)[:, None]
    frames = padded[:, idx] * _WINDOW                                   # (B, 32, 1024)
    # FFT in double precision on every NumPy version, then back to float32 like the reference
    mag = np.abs(np.fft.rfft(frames.astype(np.float64), n=N_FFT, axis=-1)).astype(np.float32)   # (B, 32, 513)
    mel = mag @ _MEL_FB_T                                                # (B, 32, 256)

    mel = np.maximum(mel, np.float32(AMIN))
    ref = mel.max(axis=(1, 2), keepdims=True)                            # per-segment reference
    db = np.float32(20.0) * np.log(mel / ref) / _LN10
    db = np.maximum(db, np.float32(-DYNAMIC_RANGE))
    out = np.float32(1.0) + db / np.float32(DYNAMIC_RANGE)
    return np.ascontiguousarray(out.transpose(0, 2, 1))                  # (B, F, T)


def extract_peaks(mel: np.ndarray, npeaks: int = NPEAKS) -> np.ndarray:
    """Spectral peaks of each segment as a point cloud. (B, F, T) -> (B, npeaks, 3).

    Point = (frequency / 255, time / 31, amplitude); points are ordered by
    amplitude, strongest first - the network relies on that order.
    """
    b = mel.shape[0]
    is_peak = (mel == max_filter_2d(mel, 1, 1)) & (mel != 0)             # 3x3 local maxima, floor excluded
    out = np.zeros((b, npeaks, 3), dtype=np.float32)
    f_scale = np.float32(N_MELS - 1)
    t_scale = np.float32(N_FRAMES - 1)
    for i in range(b):
        f_idx, t_idx = np.nonzero(is_peak[i])                           # row-major: by frequency, then time
        if len(f_idx) == 0:
            continue
        amp = mel[i, f_idx, t_idx]
        order = np.argsort(-amp, kind="stable")                         # ties: lower index first (as tf top_k)
        pts = np.stack(
            [f_idx[order].astype(np.float32) / f_scale, t_idx[order].astype(np.float32) / t_scale, amp[order]], axis=1
        )
        if len(pts) >= npeaks:
            out[i] = pts[:npeaks]
        else:                                                           # PEAK_SAMPLING = 'tile'
            reps = int(math.ceil(npeaks / len(pts)))
            out[i] = np.tile(pts, (reps, 1))[:npeaks]
    return out


def peaks_from_audio(x: np.ndarray, hop: int = SEGMENT_HOP) -> np.ndarray:
    """Clip -> (n_segments, 256, 3) point clouds."""
    return extract_peaks(melspectrogram(segment_audio(x, hop)))


def peaks_for_plot(points: np.ndarray, hop_s: float, limit: int = 800) -> list[list[float]]:
    """Flatten per-segment peaks into [t_s, f_hz, amplitude] rows for the UI.

    Segments overlap, so only the part of each segment that the next one does
    not cover is used (the last segment is used whole).
    """
    rows = []
    n = len(points)
    for i in range(n):
        p = points[i]
        t = p[:, 1].astype(np.float64)            # 0..1 across the 1 s segment
        keep = np.ones(len(p), dtype=bool) if i == n - 1 else t < hop_s
        f_hz = MEL_HZ[np.clip(np.round(p[keep, 0] * (N_MELS - 1)).astype(int), 0, N_MELS - 1)]
        rows.append(np.stack([i * hop_s + t[keep], f_hz, p[keep, 2].astype(np.float64)], axis=1))
    allp = np.unique(np.round(np.concatenate(rows), 3), axis=0) if rows else np.zeros((0, 3))
    if len(allp) > limit:                         # keep the strongest
        allp = allp[np.argsort(-allp[:, 2], kind="stable")[:limit]]
        allp = allp[np.argsort(allp[:, 0], kind="stable")]
    return [[round(float(a), 3), round(float(b), 1), round(float(c), 3)] for a, b, c in allp]
