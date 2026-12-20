"""The mix stage: the final vocal over the backing the maqam allows.

``backing`` comes from the maqam's spec (contract, section 3): ``full`` keeps drums, bass and the
harmony stem; ``reduced`` mutes the harmony stem (``other``), because a 12-tone harmony clashes
with neutral intervals, and leaves room for a drone. Levels are set by RMS, in NumPy.

The backing is brought up towards 3 dB under the vocal, but never by more than ``MAX_LIFT_DB`` over
the balance the recording had. Many library songs are a voice and one instrument: with the harmony
muted, what is left in the drum and bass stems is separation residue 50 dB or more down, and lifting
that to a fixed level put noise over the song and cost the vocal up to 10 dB at the peak limit.

With the pass-through separator the stems are silence and the mix is simply the vocal.
"""
from __future__ import annotations

import numpy as np

from . import audio

IMPLEMENTATION = "numpy-rms"
BACKING_BELOW_VOCAL_DB = 3.0       # the backing sits this far under the vocal
MAX_LIFT_DB = 6.0                  # the most the backing is raised above its balance in the recording
DRONE_BELOW_VOCAL_DB = 12.0
PEAK = 0.891                       # about -1 dBFS


def _gain(db: float) -> float:
    return 10.0 ** (db / 20.0)


def mix(vocal: np.ndarray, stems: dict[str, np.ndarray], sample_rate: int = audio.SR, *, backing: str = "full",
        drone: np.ndarray | None = None) -> np.ndarray:
    """Return the mixed preview, mono float32, as long as the vocal."""
    if backing not in ("full", "reduced"):
        raise ValueError("backing is 'full' or 'reduced'")
    vocal = np.asarray(vocal, dtype=np.float32).reshape(-1)
    length = len(vocal)
    keep = ("drums", "bass", "other") if backing == "full" else ("drums", "bass")
    bed = np.zeros(length, dtype=np.float64)
    for name in keep:
        stem = stems.get(name)
        if stem is not None and len(stem):
            bed += audio.fit_length(stem, length)
    out = vocal.astype(np.float64)
    vocal_level = audio.rms(vocal)
    bed_level = audio.rms(bed)
    if bed_level > 1e-6 and vocal_level > 1e-6:
        # As loud against the new vocal as it was against the singer (or as it is, without a vocal stem to compare with).
        sung = stems.get("vocals")
        sung_level = audio.rms(sung) if sung is not None and len(sung) else 0.0
        as_recorded = vocal_level / sung_level if sung_level > 1e-6 else 1.0
        out = out + bed * min((vocal_level / bed_level) * _gain(-BACKING_BELOW_VOCAL_DB), as_recorded * _gain(MAX_LIFT_DB))
    if drone is not None and len(drone) and vocal_level > 1e-6:
        tone = audio.fit_length(drone, length).astype(np.float64)
        level = audio.rms(tone)
        if level > 1e-6:
            out = out + tone * (vocal_level / level) * _gain(-DRONE_BELOW_VOCAL_DB)
    peak = float(np.max(np.abs(out))) if length else 0.0
    if peak > PEAK:
        out = out * (PEAK / peak)
    return out.astype(np.float32)
