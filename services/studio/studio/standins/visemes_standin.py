"""Stand-in for the viseme analyser (``packages/visemes``, Phase 4). Same signature.

The mouth opens and closes with loudness and nothing more: ``aa`` while the vocal is sounding,
weighted by how loud it is, and ``sil`` in the gaps. It does not tell vowels or consonants apart.
The expression track carries the loudness, the melody relative to the clip's median, and the
moments the voice comes in.
"""
from __future__ import annotations

import numpy as np

from anyspeed_contracts import ExpressionTrack, PitchTrack, VisemeCue, VisemeTrack

__version__ = "stand-in"

IS_STAND_IN = True
HOP_S = 0.02
OPEN_THRESHOLD = 0.12            # of the clip's loudest frame
WEIGHT_STEP = 0.2                # a new cue when the mouth opening changes by this much


def _levels(vocal: np.ndarray, sample_rate: int) -> np.ndarray:
    hop = max(1, int(round(HOP_S * sample_rate)))
    n = max(1, int(np.ceil(len(vocal) / hop)))
    padded = np.concatenate([np.asarray(vocal, dtype=np.float64), np.zeros(n * hop - len(vocal))])
    level = np.sqrt(np.mean(padded.reshape(n, hop) ** 2, axis=1))
    if n >= 3:                                   # a 60 ms moving average keeps the mouth from flickering
        level = np.convolve(np.concatenate([level[:1], level, level[-1:]]), np.ones(3) / 3.0, mode="valid")
    peak = float(level.max())
    return level / peak if peak > 1e-9 else np.zeros(n)


def analyse(vocal, sample_rate: int, *, pitch: PitchTrack | None = None) -> tuple[VisemeTrack, ExpressionTrack]:
    x = np.asarray(vocal, dtype=np.float32).reshape(-1)
    if len(x) == 0:
        raise ValueError("cannot analyse an empty vocal")
    duration = len(x) / float(sample_rate)
    energy = _levels(x, sample_rate)
    hop_s = HOP_S

    cues: list[VisemeCue] = []
    onsets: list[float] = []
    state, weight = None, 0.0
    for i, level in enumerate(energy):
        t = round(i * hop_s, 4)
        if t >= duration:
            break
        opening = level >= OPEN_THRESHOLD
        viseme = "aa" if opening else "sil"
        target = round(float(min(1.0, 0.35 + 0.65 * level)), 2) if opening else 1.0
        if viseme != state or (opening and abs(target - weight) >= WEIGHT_STEP):
            if viseme == "aa" and state != "aa":
                onsets.append(t)
            cues.append(VisemeCue(t, viseme, target))
            state, weight = viseme, target
    if not cues:
        cues.append(VisemeCue(0.0, "sil", 1.0))

    melody: list[float | None] = [None] * len(energy)
    if pitch is not None and len(pitch.f0_hz):
        f0 = np.asarray(pitch.f0_hz, dtype=np.float64)
        voiced = f0[f0 > 0]
        if len(voiced):
            median = float(np.median(voiced))
            for i in range(len(energy)):
                j = int(round(i * hop_s / pitch.hop_s))
                if j < len(f0) and f0[j] > 0:
                    melody[i] = float(np.clip(np.log2(f0[j] / median), -1.0, 1.0))

    visemes = VisemeTrack(duration_s=duration, cues=tuple(cues))
    expression = ExpressionTrack(hop_s=hop_s, energy=tuple(float(np.clip(e, 0.0, 1.0)) for e in energy), pitch=tuple(melody),
                                 onsets_s=tuple(onsets))
    return visemes, expression
