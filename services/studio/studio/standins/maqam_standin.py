"""Stand-in for the maqam engine (``packages/maqam``, Phase 5). Same signatures, no retuning.

- ``list_maqamat`` returns the five maqamat with the nominal degrees of the table in
  docs/PERSONA_ROADMAP.md (Phase 5). Hijaz is listed there as "full backing or reduced, by ear";
  the stand-in says ``full``. The real package's data replaces all of this.
- ``extract_pitch`` is a plain autocorrelation pitch tracker: good enough to drive the avatar's
  expression, not good enough to retune by.
- ``retune`` returns the vocal unchanged and says so in ``warnings``. The Studio then leaves
  ``maqam_id`` out of the performance, so nothing claims a maqam that was not applied.
"""
from __future__ import annotations

import numpy as np

from anyspeed_contracts import MAQAM_IDS, ContractError, MaqamResult, MaqamSpec, PitchTrack

__version__ = "stand-in"

IS_STAND_IN = True
NOT_RETUNED = "stand-in maqam stage: the vocal was not retuned (packages/maqam is not installed)"

# (id, name, nominal degrees in cents above the tonic, backing) - docs/PERSONA_ROADMAP.md, Phase 5 table
_NOMINAL = (
    ("nahawand", "Nahawand", (0, 200, 300, 500, 700, 800, 1100), "full"),
    ("hijaz", "Hijaz", (0, 100, 400, 500, 700, 800, 1000), "full"),
    ("rast", "Rast", (0, 200, 350, 500, 700, 900, 1050), "reduced"),
    ("bayati", "Bayati", (0, 150, 300, 500, 700, 800, 1000), "reduced"),
    ("saba", "Saba", (0, 150, 300, 400, 700, 800, 1000), "reduced"),
)

F0_MIN_HZ = 65.0
F0_MAX_HZ = 1000.0
FRAME_S = 0.046
VOICING_THRESHOLD = 0.5
NEAR_BEST = 0.97


def list_maqamat(flavour: str = "nominal") -> list[MaqamSpec]:
    if flavour != "nominal":
        raise ContractError(f"the stand-in knows the nominal flavour only, not {flavour!r}")
    return [MaqamSpec(i, name, tuple(float(d) for d in degrees), backing, "nominal") for i, name, degrees, backing in _NOMINAL]


def extract_pitch(vocal, sample_rate: int, *, hop_s: float = 0.01) -> PitchTrack:
    """Autocorrelation pitch per frame; 0 where the frame is quiet or not periodic enough."""
    x = np.asarray(vocal, dtype=np.float64).reshape(-1)
    hop = max(1, int(round(hop_s * sample_rate)))
    frame = int(round(FRAME_S * sample_rate))
    n_frames = max(1, int(np.ceil(len(x) / hop)))
    padded = np.concatenate([np.zeros(frame // 2), x, np.zeros(frame + hop)])
    index = np.arange(frame)[None, :] + hop * np.arange(n_frames)[:, None]
    lag_min = max(2, int(sample_rate / F0_MAX_HZ))
    lag_max = min(frame - 2, int(sample_rate / F0_MIN_HZ))
    window = np.hanning(frame)
    f0 = np.zeros(n_frames)
    level = np.zeros(n_frames)
    size = 1 << int(np.ceil(np.log2(2 * frame)))
    # the autocorrelation of the window itself, to undo its taper on long lags
    taper = np.fft.irfft(np.abs(np.fft.rfft(window, size)) ** 2)[:lag_max + 2]
    taper = taper / taper[0]
    for start in range(0, n_frames, 512):
        block = padded[index[start:start + 512]]
        level[start:start + len(block)] = np.sqrt(np.mean(block ** 2, axis=1))
        spectrum = np.fft.rfft(block * window, size, axis=1)
        acf = np.fft.irfft(np.abs(spectrum) ** 2, axis=1)[:, :lag_max + 2]
        energy = acf[:, :1]
        acf = acf / np.maximum(energy, 1e-12) / np.maximum(taper[None, :], 1e-3)
        search = acf[:, lag_min:lag_max + 1]
        # A lag of two periods scores about as well as one period, so take the shortest lag within 3% of the best.
        # (A wider margin starts picking half a period when the second harmonic is strong: measured on the test tones.)
        best = search.max(axis=1, keepdims=True)
        first = np.argmax(search >= NEAR_BEST * best, axis=1)
        rows = np.arange(len(block))
        # walk to the local peak after the first lag that is good enough
        peak = first.copy()
        for _ in range(64):
            nxt = np.minimum(peak + 1, search.shape[1] - 1)
            move = search[rows, nxt] > search[rows, peak]
            if not move.any():
                break
            peak = np.where(move, nxt, peak)
        lag = peak + lag_min
        a, b, c = acf[rows, lag - 1], acf[rows, lag], acf[rows, lag + 1]
        denom = a - 2 * b + c
        offset = np.where(np.abs(denom) > 1e-12, 0.5 * (a - c) / np.where(np.abs(denom) > 1e-12, denom, 1.0), 0.0)
        refined = lag + np.clip(offset, -1.0, 1.0)
        voiced = (b >= VOICING_THRESHOLD) & (energy[:, 0] > 0)
        f0[start:start + len(block)] = np.where(voiced, sample_rate / refined, 0.0)
    peak_level = float(level.max()) if len(level) else 0.0
    quiet = level < max(1e-4, 0.03 * peak_level)
    f0[quiet] = 0.0
    f0[(f0 < F0_MIN_HZ) | (f0 > F0_MAX_HZ)] = 0.0
    rms = np.clip(level, 0.0, 1.0)
    return PitchTrack(hop_s=hop / sample_rate, f0_hz=tuple(float(v) for v in f0), rms=tuple(float(v) for v in rms))


def detect_tonic(pitch: PitchTrack) -> tuple[float, str]:
    """Not a tonic detector: the median sung pitch, so the stand-in has a positive number to report."""
    voiced = [f for f in pitch.f0_hz if f > 0]
    return (float(np.median(voiced)) if voiced else 220.0), "unknown"


def segment_notes(pitch: PitchTrack, *, tonic_hz: float | None = None) -> list:
    return []


def retune(vocal, sample_rate: int, maqam_id: str, *, tonic_hz: float | None = None, flavour: str = "nominal",
           pitch: PitchTrack | None = None) -> MaqamResult:
    if maqam_id not in MAQAM_IDS:
        raise ContractError(f"unknown maqam id {maqam_id!r}")
    audio = np.ascontiguousarray(np.asarray(vocal, dtype=np.float32).reshape(-1))
    detected = tonic_hz is None
    if tonic_hz is None:
        tonic_hz, _ = detect_tonic(pitch if pitch is not None else extract_pitch(audio, sample_rate))
    return MaqamResult(audio=audio, sample_rate=int(sample_rate), maqam_id=maqam_id, tonic_hz=float(tonic_hz), tonic_detected=detected,
                       notes_before=[], notes_after=[], within_15_cents=None, source_mode=None, warnings=[NOT_RETUNED])
