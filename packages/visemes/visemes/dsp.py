"""Signal helpers for the viseme analyser. NumPy only: no SciPy, no librosa."""
from __future__ import annotations

import numpy as np

ANALYSIS_RATE = 16000      # everything is analysed at this rate; 8 kHz of bandwidth covers F1..F3 and the sibilants
EPS = 1e-12


def to_mono(x) -> np.ndarray:
    """Any array of samples -> mono float32. A 2-D array is (samples, channels)."""
    a = np.asarray(x, dtype=np.float32)
    if a.ndim == 2:
        a = a.mean(axis=1)
    if a.ndim != 1:
        raise ValueError("expected a mono vocal (1-D array) or (samples, channels)")
    return np.nan_to_num(a, copy=False)


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Windowed-sinc low-pass, then linear interpolation. Good enough for analysis, not for listening."""
    if sr_in == sr_out or len(x) == 0:
        return x.astype(np.float32, copy=True)
    ratio = sr_out / sr_in
    if ratio < 1.0:
        fc = 0.45 * ratio                           # cut-off in cycles per input sample
        n = np.arange(127) - 63
        h = 2 * fc * np.sinc(2 * fc * n) * np.hamming(127)
        x = np.convolve(x, h / h.sum(), mode="same")
    n_out = max(1, int(round(len(x) * ratio)))
    return np.interp(np.arange(n_out) / ratio, np.arange(len(x)), x).astype(np.float32)


def frames(x: np.ndarray, size: int, hop: int) -> np.ndarray:
    """Frames of ``size`` samples; frame ``i`` is centred on sample ``i * hop``. Zero-padded at the edges."""
    pad = size // 2
    xp = np.pad(x, (pad, size - pad))
    n = 1 + len(x) // hop
    idx = np.arange(size)[None, :] + hop * np.arange(n)[:, None]
    return xp[idx]


def rms_db(fr: np.ndarray) -> np.ndarray:
    return 20.0 * np.log10(np.sqrt(np.mean(fr.astype(np.float64) ** 2, axis=1)) + 1e-9)


def band_shares(fr: np.ndarray, sr: int, edges: tuple[float, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Share of each frame's power in the bands between ``edges`` (Hz), and the spectral centroid (Hz)."""
    nfft = 512
    p = np.abs(np.fft.rfft(fr * np.hanning(fr.shape[1]), nfft, axis=1)) ** 2
    f = np.fft.rfftfreq(nfft, 1.0 / sr)
    total = p.sum(axis=1) + EPS
    shares = np.stack([p[:, (f >= lo) & (f < hi)].sum(axis=1) / total for lo, hi in zip(edges, edges[1:])], axis=1)
    return shares, (p * f).sum(axis=1) / total


def f0_autocorr(x: np.ndarray, sr: int, hop: int, *, fmin: float = 70.0, fmax: float = 900.0) -> tuple[np.ndarray, np.ndarray]:
    """Pitch per frame by normalised autocorrelation: (f0 in Hz, strength 0..1). No voicing decision is made here."""
    size = int(0.04 * sr)
    win = np.hanning(size)
    fr = frames(x, size, hop) * win
    nfft = 1 << (2 * size - 1).bit_length()
    r = np.fft.irfft(np.abs(np.fft.rfft(fr, nfft, axis=1)) ** 2, nfft, axis=1)
    wr = np.fft.irfft(np.abs(np.fft.rfft(win, nfft)) ** 2, nfft)       # the window's own autocorrelation
    lo, hi = max(2, int(sr / fmax)), min(size - 2, int(sr / fmin))
    nr = r[:, : hi + 2] / (r[:, :1] + EPS) / (wr[: hi + 2] / wr[0])
    seg = nr[:, lo : hi + 1]
    peak = seg.max(axis=1)
    # The first local maximum close to the best one: prefers the true period over its multiples.
    local = np.zeros_like(seg, dtype=bool)
    local[:, 1:-1] = (seg[:, 1:-1] > seg[:, :-2]) & (seg[:, 1:-1] >= seg[:, 2:])
    cand = local & (seg >= 0.9 * peak[:, None])
    first = np.where(cand.any(axis=1), cand.argmax(axis=1), seg.argmax(axis=1))
    lag = first + lo
    rows = np.arange(len(lag))
    a, b, c = nr[rows, lag - 1], nr[rows, lag], nr[rows, lag + 1]
    denom = a - 2 * b + c
    shift = np.where(np.abs(denom) > EPS, 0.5 * (a - c) / np.where(np.abs(denom) > EPS, denom, 1.0), 0.0)
    f0 = sr / (lag + np.clip(shift, -1, 1))
    return f0, np.clip(b, 0.0, 1.0)


def lpc(fr: np.ndarray, order: int) -> np.ndarray:
    """Linear-prediction coefficients per frame (autocorrelation method, Levinson-Durbin), ``a[:, 0] == 1``."""
    n = fr.shape[1]
    nfft = 1 << (2 * n - 1).bit_length()
    r = np.fft.irfft(np.abs(np.fft.rfft(fr, nfft, axis=1)) ** 2, nfft, axis=1)[:, : order + 1].astype(np.float64)
    r[:, 0] = r[:, 0] * (1 + 1e-6) + 1e-9                               # a little white noise keeps it stable
    a = np.zeros((fr.shape[0], order + 1))
    a[:, 0] = 1.0
    err = r[:, 0].copy()
    for i in range(1, order + 1):
        acc = r[:, i] + np.sum(a[:, 1:i] * r[:, i - 1 : 0 : -1], axis=1)
        k = -acc / err
        prev = a.copy()
        a[:, 1:i] = prev[:, 1:i] + k[:, None] * prev[:, i - 1 : 0 : -1]
        a[:, i] = k
        err = err * np.maximum(1 - k * k, 1e-9)
    return a


FORMANT_RATE = 10000       # formants are searched below 5 kHz with ten poles, the usual setting for speech


def formants(x: np.ndarray, sr: int, hop_s: float, *, order: int = 10, count: int = 3) -> np.ndarray:
    """The lowest ``count`` formant frequencies per frame of ``hop_s`` seconds (Hz), NaN where none was found."""
    y = resample(x, sr, FORMANT_RATE)
    size, hop = int(0.025 * FORMANT_RATE), int(round(hop_s * FORMANT_RATE))
    pre = np.append(y[:1], y[1:] - 0.97 * y[:-1])
    a = lpc(frames(pre, size, hop) * np.hamming(size), order)
    comp = np.zeros((a.shape[0], order, order))
    comp[:, 0, :] = -a[:, 1:]
    comp[:, np.arange(1, order), np.arange(order - 1)] = 1.0
    z = np.linalg.eigvals(comp)
    freq = np.angle(z) * FORMANT_RATE / (2 * np.pi)
    bw = -np.log(np.abs(z) + EPS) * FORMANT_RATE / np.pi
    ok = (z.imag > 0) & (freq > 150.0) & (freq < FORMANT_RATE / 2 - 300.0) & (bw < 700.0)
    out = np.sort(np.where(ok, freq, np.inf), axis=1)[:, :count]
    return np.where(np.isfinite(out), out, np.nan)


def median_filter(x: np.ndarray, width: int) -> np.ndarray:
    """Running median of odd ``width``; NaN-aware (a window of only NaN stays NaN)."""
    if width <= 1 or len(x) == 0:
        return x.copy()
    half = width // 2
    xp = np.pad(x.astype(np.float64), (half, half), mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(xp, width)
    with np.errstate(all="ignore"):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            return np.nanmedian(win, axis=1)


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Half-open index ranges where ``mask`` is true."""
    if len(mask) == 0:
        return []
    d = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))
