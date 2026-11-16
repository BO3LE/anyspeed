"""Audio input: WAV decoding and resampling, with NumPy only.

The browser normally uploads 8 kHz mono 16-bit PCM, so the fast path does no
resampling at all. Everything else (other rates, stereo, float or 24-bit
samples) is accepted and converted here so the API needs no ffmpeg/SciPy.
"""

from __future__ import annotations

import struct
from fractions import Fraction

import numpy as np

from . import SAMPLE_RATE


class AudioError(ValueError):
    """Raised when the uploaded bytes are not a WAV file we can read."""


_WAVE_FORMAT_PCM = 0x0001
_WAVE_FORMAT_IEEE_FLOAT = 0x0003
_WAVE_FORMAT_EXTENSIBLE = 0xFFFE


def decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    """Decode a RIFF/WAVE byte string.

    Returns ``(samples, sample_rate)`` where ``samples`` is float32 mono in
    [-1, 1]. Multi-channel audio is averaged to mono.
    """
    if len(data) < 12 or data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioError("not a RIFF/WAVE file")

    fmt = None
    pcm = None
    pos = 12
    n = len(data)
    while pos + 8 <= n:
        chunk_id = data[pos : pos + 4]
        (chunk_size,) = struct.unpack_from("<I", data, pos + 4)
        body = pos + 8
        if chunk_id == b"fmt ":
            if chunk_size < 16:
                raise AudioError("truncated fmt chunk")
            tag, channels, rate, _byte_rate, _align, bits = struct.unpack_from("<HHIIHH", data, body)
            if tag == _WAVE_FORMAT_EXTENSIBLE and chunk_size >= 26:
                # the real format tag is the first two bytes of the SubFormat GUID
                (tag,) = struct.unpack_from("<H", data, body + 24)
            fmt = (tag, channels, rate, bits)
        elif chunk_id == b"data":
            # some encoders stream with a 0 / 0xFFFFFFFF size: take what is there
            end = min(body + chunk_size, n) if 0 < chunk_size < 0xFFFFFFFF else n
            pcm = data[body:end]
            if fmt is not None:
                break
        pos = body + chunk_size + (chunk_size & 1)  # chunks are word aligned

    if fmt is None or pcm is None:
        raise AudioError("WAV file has no fmt/data chunk")

    tag, channels, rate, bits = fmt
    if channels < 1 or rate < 1000 or rate > 384000:
        raise AudioError(f"unsupported WAV layout ({channels} ch, {rate} Hz)")

    if tag == _WAVE_FORMAT_PCM:
        if bits == 16:
            x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
        elif bits == 8:  # unsigned
            x = (np.frombuffer(pcm, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        elif bits == 24:
            raw = np.frombuffer(pcm[: len(pcm) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            val = raw[:, 0] | (raw[:, 1] << 8) | (raw[:, 2] << 16)
            val = np.where(val >= 1 << 23, val - (1 << 24), val)
            x = val.astype(np.float32) / float(1 << 23)
        elif bits == 32:
            x = np.frombuffer(pcm[: len(pcm) // 4 * 4], dtype="<i4").astype(np.float32) / float(1 << 31)
        else:
            raise AudioError(f"unsupported PCM bit depth: {bits}")
    elif tag == _WAVE_FORMAT_IEEE_FLOAT:
        if bits == 32:
            x = np.frombuffer(pcm[: len(pcm) // 4 * 4], dtype="<f4").astype(np.float32)
        elif bits == 64:
            x = np.frombuffer(pcm[: len(pcm) // 8 * 8], dtype="<f8").astype(np.float32)
        else:
            raise AudioError(f"unsupported float bit depth: {bits}")
        x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
    else:
        raise AudioError(f"unsupported WAV encoding (format tag {tag:#06x})")

    if channels > 1:
        x = x[: len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    return np.ascontiguousarray(x, dtype=np.float32), int(rate)


def resample(x: np.ndarray, sr_in: int, sr_out: int = SAMPLE_RATE, half_width: int = 16) -> np.ndarray:
    """Band-limited resampling by windowed-sinc interpolation.

    Each output sample is a Hann-windowed sinc sum over ``half_width`` zero
    crossings on either side. When downsampling the sinc is widened so it also
    acts as the anti-aliasing low-pass.
    """
    if sr_in == sr_out or len(x) == 0:
        return x.astype(np.float32, copy=False)

    ratio = Fraction(sr_out, sr_in)
    cutoff = min(1.0, float(ratio)) * 0.96          # leave a small guard band below Nyquist
    taps = int(np.ceil(half_width / cutoff))          # reach, in input samples, on each side
    n_out = int(np.floor(len(x) * float(ratio)))
    if n_out <= 0:
        return np.zeros(0, dtype=np.float32)

    t = np.arange(n_out, dtype=np.float64) * (sr_in / sr_out)   # output instants on the input grid
    base = np.floor(t).astype(np.int64)
    frac = t - base

    xp = np.concatenate([np.zeros(taps, np.float64), x.astype(np.float64), np.zeros(taps + 1, np.float64)])
    out = np.zeros(n_out, dtype=np.float64)
    norm = np.zeros(n_out, dtype=np.float64)
    for k in range(-taps + 1, taps + 1):
        d = k - frac                                   # distance from the output instant
        w = 0.5 + 0.5 * np.cos(np.pi * d / taps)       # Hann window over [-taps, taps]
        w[np.abs(d) >= taps] = 0.0
        h = cutoff * np.sinc(cutoff * d) * w
        out += xp[base + k + taps] * h
        norm += h
    # normalising by the kernel sum keeps DC gain at exactly 1 for every phase
    out /= np.where(np.abs(norm) > 1e-9, norm, 1.0)
    return out.astype(np.float32)


def to_engine_rate(x: np.ndarray, sr: int) -> np.ndarray:
    """Return the clip as float32 mono at the engines' sample rate (8 kHz)."""
    return resample(x, sr, SAMPLE_RATE) if sr != SAMPLE_RATE else x.astype(np.float32, copy=False)


def rms_db(x: np.ndarray) -> float:
    """Clip loudness in dBFS (floor at -120 dB)."""
    if len(x) == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return float(max(-120.0, 20.0 * np.log10(max(rms, 1e-6))))


def encode_wav_pcm16(x: np.ndarray, sr: int = SAMPLE_RATE) -> bytes:
    """Encode float mono samples as a 16-bit PCM WAV (used by tests and the pipeline)."""
    pcm = np.clip(np.round(x.astype(np.float64) * 32768.0), -32768, 32767).astype("<i2").tobytes()
    header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, _WAVE_FORMAT_PCM, 1, sr, sr * 2, 2, 16)
    header += b"data" + struct.pack("<I", len(pcm))
    return header + pcm
