"""Shared signal-processing blocks (NumPy only).

Both engines start from the same idea - spectrogram peaks - so they share the
STFT. The mel filterbank reproduces ``librosa.filters.mel`` (Slaney scale,
Slaney area normalisation), which is what the PeakNetFP authors' front end uses
through kapre.
"""

from __future__ import annotations

import numpy as np

N_FFT = 1024      # 128 ms at 8 kHz
HOP = 256         # 32 ms  -> 31.25 frames per second


def hann_periodic(n: int) -> np.ndarray:
    """Periodic Hann window, identical to ``tf.signal.hann_window(n)``."""
    return (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(n) / n)).astype(np.float32)


_WINDOW = hann_periodic(N_FFT)


def frame_signal(x: np.ndarray, frame_length: int, hop: int) -> np.ndarray:
    """Slice ``x`` into overlapping frames (no padding): shape (n_frames, frame_length)."""
    if len(x) < frame_length:
        return np.zeros((0, frame_length), dtype=x.dtype)
    n_frames = 1 + (len(x) - frame_length) // hop
    idx = np.arange(frame_length)[None, :] + hop * np.arange(n_frames)[:, None]
    return x[idx]


def stft_magnitude(x: np.ndarray, n_fft: int = N_FFT, hop: int = HOP, center: bool = True) -> np.ndarray:
    """Magnitude STFT, shape (n_frames, n_fft // 2 + 1), float32.

    With ``center=True`` the signal is zero-padded by ``n_fft // 2`` on both
    sides, so frame ``k`` is centred on sample ``k * hop`` (the authors pad the
    same way before kapre's STFT).
    """
    x = np.asarray(x, dtype=np.float32)
    if center:
        pad = n_fft // 2
        x = np.concatenate([np.zeros(pad, np.float32), x, np.zeros(pad, np.float32)])
    frames = frame_signal(x, n_fft, hop)
    window = _WINDOW if n_fft == N_FFT else hann_periodic(n_fft)
    spec = np.fft.rfft((frames * window).astype(np.float64), n=n_fft, axis=1)
    return np.abs(spec).astype(np.float32)


def _hz_to_mel(f: np.ndarray) -> np.ndarray:
    f = np.asarray(f, dtype=np.float64)
    f_sp = 200.0 / 3.0
    min_log_hz = 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = np.log(6.4) / 27.0
    return np.where(f >= min_log_hz, min_log_mel + np.log(np.maximum(f, 1e-12) / min_log_hz) / logstep, f / f_sp)


def _mel_to_hz(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float64)
    f_sp = 200.0 / 3.0
    min_log_hz = 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = np.log(6.4) / 27.0
    return np.where(m >= min_log_mel, min_log_hz * np.exp(logstep * (m - min_log_mel)), f_sp * m)


def mel_filterbank(sr: int, n_fft: int, n_mels: int, f_min: float, f_max: float) -> np.ndarray:
    """Slaney-style mel filterbank, shape (n_mels, n_fft // 2 + 1), float32.

    Port of ``librosa.filters.mel(sr, n_fft, n_mels, fmin, fmax, htk=False, norm='slaney')``.
    """
    n_freq = 1 + n_fft // 2
    fft_freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    mel_pts = _mel_to_hz(np.linspace(_hz_to_mel(f_min), _hz_to_mel(f_max), n_mels + 2))
    fdiff = np.diff(mel_pts)
    ramps = mel_pts[:, None] - fft_freqs[None, :]

    weights = np.zeros((n_mels, n_freq), dtype=np.float64)
    for i in range(n_mels):
        lower = -ramps[i] / fdiff[i]
        upper = ramps[i + 2] / fdiff[i + 1]
        weights[i] = np.maximum(0.0, np.minimum(lower, upper))
    enorm = 2.0 / (mel_pts[2 : n_mels + 2] - mel_pts[:n_mels])
    weights *= enorm[:, None]
    return weights.astype(np.float32)


def mel_center_frequencies(n_mels: int, f_min: float, f_max: float) -> np.ndarray:
    """Centre frequency in Hz of each mel band (for plotting peaks)."""
    return _mel_to_hz(np.linspace(_hz_to_mel(f_min), _hz_to_mel(f_max), n_mels + 2))[1:-1]


def max_filter_2d(a: np.ndarray, half_rows: int, half_cols: int) -> np.ndarray:
    """Running maximum over a (2*half_rows+1) x (2*half_cols+1) window.

    Works on the last two axes and treats everything outside the array as -inf
    (the same as a 'SAME'-padded max-pool). Separable, so it stays cheap for
    large neighbourhoods.
    """
    out = a
    for axis, half in ((-2, half_rows), (-1, half_cols)):
        if half <= 0:
            continue
        n = out.shape[axis]
        pad = [(0, 0)] * out.ndim
        pad[axis] = (half, half)
        padded = np.pad(out, pad, mode="constant", constant_values=-np.inf)
        acc = None
        for shift in range(2 * half + 1):
            sl = [slice(None)] * out.ndim
            sl[axis] = slice(shift, shift + n)
            view = padded[tuple(sl)]
            acc = view if acc is None else np.maximum(acc, view)
        out = acc
    return out
