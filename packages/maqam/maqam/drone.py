"""A tonic-and-fifth drone to put under a retuned vocal.

Rast, Bayati and Saba cannot sit on a twelve-tone harmony stem, so their arrangement is drums,
bass and a drone (``MaqamSpec.backing == "reduced"``). This makes the drone: the tonic in a low
register, its octave, and the fifth where the maqam has one. It is returned on its own; mixing
it with the vocal and the stems is the Studio's job.
"""
from __future__ import annotations

import math

import numpy as np

from anyspeed_contracts import MaqamSpec

__all__ = ["drone"]

_LOW_HZ = (65.0, 130.0)      # the drone's tonic is brought into this octave (C2 up to C3)
_PARTIALS = 8


def _voice(freq: float, t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """One sustained string-like tone: a few partials, each breathing slowly on its own."""
    out = np.zeros_like(t)
    for k in range(1, _PARTIALS + 1):
        if k * freq > 6000.0:
            break
        slow = 1.0 + 0.25 * np.sin(2 * math.pi * rng.uniform(0.07, 0.19) * t + rng.uniform(0, 2 * math.pi))
        out += slow * np.sin(2 * math.pi * k * freq * t + rng.uniform(0, 2 * math.pi)) / k ** 1.6
    return out


def drone(tonic_hz: float, duration_s: float, sample_rate: int, *, maqam: MaqamSpec | None = None, fifth: bool = True,
          level: float = 0.2, seed: int = 0) -> np.ndarray:
    """A drone on ``tonic_hz`` (any octave; it is brought down to a low register).

    With ``maqam`` given, the fifth is tuned to that maqam's own fifth degree and left out if the
    maqam has no degree near a fifth; without it, a just fifth (702 cents) is used. Returns
    float32 mono of ``duration_s`` at ``sample_rate``, peaking at ``level``.
    """
    if not (math.isfinite(tonic_hz) and tonic_hz > 0):
        raise ValueError("tonic_hz must be a positive frequency")
    if not (duration_s > 0 and sample_rate >= 8000 and 0 < level <= 1):
        raise ValueError("duration_s must be positive, sample_rate at least 8000 Hz, level in 0..1")
    low = tonic_hz
    while low >= _LOW_HZ[1]:
        low /= 2.0
    while low < _LOW_HZ[0]:
        low *= 2.0
    fifth_cents: float | None = 702.0
    if maqam is not None:
        near = [c for c in maqam.degrees_cents if 650.0 <= c <= 750.0]
        fifth_cents = near[0] if near else None
    rng = np.random.default_rng(seed)
    n = int(round(duration_s * sample_rate))
    t = np.arange(n) / sample_rate
    y = _voice(low, t, rng) + 0.6 * _voice(2.0 * low, t, rng)
    if fifth and fifth_cents is not None:
        y += 0.5 * _voice(low * 2.0 ** (fifth_cents / 1200.0), t, rng)
    fade = min(n // 2, int(0.4 * sample_rate))
    if fade > 0:
        ramp = 0.5 * (1.0 - np.cos(math.pi * np.arange(fade) / fade))
        y[:fade] *= ramp
        y[-fade:] *= ramp[::-1]
    peak = float(np.max(np.abs(y))) or 1.0
    return (level * y / peak).astype(np.float32)
