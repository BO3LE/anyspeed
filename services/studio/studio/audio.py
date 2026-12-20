"""Audio in and out of the Studio: decode, resample, cut, write, hash.

A vocal between stages is mono float32 in -1..1 at 44,100 Hz (contract, section 2). NumPy and
soundfile only. ``ffmpeg`` is used as a fallback decoder when it happens to be on the PATH (browser
recordings are often WebM or MP4, which libsndfile cannot read); the Studio works without it.
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from anyspeed_contracts import VOCAL_SAMPLE_RATE

SR = VOCAL_SAMPLE_RATE


class AudioError(ValueError):
    """The bytes could not be read as audio."""


def to_mono(samples: np.ndarray) -> np.ndarray:
    x = np.asarray(samples, dtype=np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    return np.ascontiguousarray(x.reshape(-1), dtype=np.float32)


def resample(x: np.ndarray, sr_in: int, sr_out: int, *, zero_crossings: int = 16) -> np.ndarray:
    """Band-limited resampling with a Hann-windowed sinc, in NumPy.

    The cut-off follows the lower of the two rates, so downsampling does not alias.
    """
    x = np.asarray(x, dtype=np.float64).reshape(-1)
    if sr_in == sr_out or len(x) == 0:
        return x.astype(np.float32)
    ratio = sr_out / sr_in
    n_out = int(round(len(x) * ratio))
    cutoff = min(1.0, ratio)
    half = int(np.ceil(zero_crossings / cutoff))
    padded = np.concatenate([np.zeros(half), x, np.zeros(half + 1)])
    offsets = np.arange(-half + 1, half + 1)
    out = np.empty(n_out, dtype=np.float64)
    chunk = 16384
    for start in range(0, n_out, chunk):
        position = np.arange(start, min(start + chunk, n_out)) / ratio
        base = np.floor(position).astype(np.int64)
        distance = offsets[None, :] - (position - base)[:, None]
        weights = np.sinc(cutoff * distance) * (0.5 + 0.5 * np.cos(np.pi * distance / half))
        weights /= weights.sum(axis=1, keepdims=True)
        out[start:start + len(position)] = np.sum(padded[base[:, None] + offsets[None, :] + half] * weights, axis=1)
    return out.astype(np.float32)


def _decode_with_ffmpeg(data: bytes) -> tuple[np.ndarray, int]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioError("the file is not a format the Studio can read (WAV, FLAC, OGG, MP3)")
    with tempfile.TemporaryDirectory(prefix="studio-decode-") as tmp:
        source = Path(tmp) / "input.bin"
        source.write_bytes(data)
        try:
            done = subprocess.run(
                [ffmpeg, "-v", "error", "-nostdin", "-i", str(source), "-vn", "-f", "wav", "-acodec", "pcm_s16le",
                 "-ac", "1", "-ar", str(SR), "pipe:1"],
                capture_output=True, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AudioError("the file could not be decoded") from exc
    if done.returncode != 0 or not done.stdout:
        raise AudioError("the file could not be decoded as audio")
    try:
        samples, rate = sf.read(io.BytesIO(done.stdout), dtype="float32", always_2d=True)
    except Exception as exc:                                  # noqa: BLE001 - any libsndfile failure means "not audio"
        raise AudioError("the file could not be decoded as audio") from exc
    return to_mono(samples), int(rate)


def decode(source: bytes | str | os.PathLike) -> tuple[np.ndarray, int]:
    """Decode audio bytes or a file into mono float32 at the file's own rate."""
    data = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    try:
        samples, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    except Exception:                                          # noqa: BLE001 - try the fallback decoder
        return _decode_with_ffmpeg(bytes(data))
    return to_mono(samples), int(rate)


def load_vocal(source: bytes | str | os.PathLike) -> np.ndarray:
    """Decode and bring to the contract's vocal format: mono float32 at 44,100 Hz."""
    samples, rate = decode(source)
    return resample(samples, rate, SR) if rate != SR else samples


def duration_of(path: str | os.PathLike) -> float:
    info = sf.info(str(path))
    return info.frames / float(info.samplerate)


def excerpt(x: np.ndarray, start_s: float, duration_s: float, sample_rate: int = SR) -> np.ndarray:
    a = int(round(start_s * sample_rate))
    b = a + int(round(duration_s * sample_rate))
    return np.ascontiguousarray(x[a:b], dtype=np.float32)


def fit_length(x: np.ndarray, length: int) -> np.ndarray:
    """Trim or zero-pad to exactly ``length`` samples."""
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    if len(x) >= length:
        return np.ascontiguousarray(x[:length])
    return np.concatenate([x, np.zeros(length - len(x), dtype=np.float32)])


def rms(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=np.float64)
    return float(np.sqrt(np.mean(x * x))) if len(x) else 0.0


def write_wav(path: str | os.PathLike, x: np.ndarray, sample_rate: int = SR) -> None:
    sf.write(str(path), np.clip(np.asarray(x, dtype=np.float32), -1.0, 1.0), sample_rate, format="WAV", subtype="PCM_16")


def write_mp3(path: str | os.PathLike, x: np.ndarray, sample_rate: int = SR) -> None:
    sf.write(str(path), np.clip(np.asarray(x, dtype=np.float32), -1.0, 1.0), sample_rate, format="MP3", subtype="MPEG_LAYER_III")


def file_sha256(path: str | os.PathLike) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def align_to(reference: np.ndarray, other: np.ndarray, sample_rate: int = SR, *, max_shift_s: float = 0.25) -> np.ndarray:
    """Shift ``other`` so that it starts and stops with ``reference``, and give it the same length.

    A converted vocal can come back with a small delay (an MP3 decoder adds one). The backing stems
    were cut from the original, so the vocal is moved back onto them before mixing. The shift is
    found by matching where the loudness rises and falls, on a 5 ms grid, so it is good to about
    5 ms. If no shift is clearly better than none, the timing is left alone.
    """
    hop = max(1, int(round(0.005 * sample_rate)))

    def changes(x: np.ndarray) -> np.ndarray:
        n = len(x) // hop
        if n < 2:
            return np.zeros(1)
        level = np.sqrt(np.mean(np.asarray(x[:n * hop], dtype=np.float64).reshape(n, hop) ** 2, axis=1))
        return np.diff(level, prepend=level[0])

    ref, oth = changes(reference), changes(other)
    n = min(len(ref), len(oth))
    max_lag = int(round(max_shift_s * sample_rate / hop))
    if n < 8 or float(np.max(np.abs(ref[:n]))) < 1e-6 or float(np.max(np.abs(oth[:n]))) < 1e-6:
        return fit_length(other, len(reference))

    def score_at(lag: int) -> float:                           # positive lag: `other` is late
        if lag >= 0:
            a, b = ref[:n - lag], oth[lag:n]
        else:
            a, b = ref[-lag:n], oth[:n + lag]
        return float(np.dot(a, b)) if len(a) >= 4 else -np.inf

    zero = score_at(0)
    best_lag, best_score = 0, zero
    for lag in range(-max_lag, max_lag + 1):
        score = score_at(lag)
        if score > best_score:
            best_lag, best_score = lag, score
    if best_score <= 0 or best_score <= zero * 1.02:           # no clear winner: leave the timing alone
        best_lag = 0
    shift = best_lag * hop
    if shift > 0:
        moved = other[shift:]
    elif shift < 0:
        moved = np.concatenate([np.zeros(-shift, dtype=np.float32), np.asarray(other, dtype=np.float32)])
    else:
        moved = other
    return fit_length(moved, len(reference))
