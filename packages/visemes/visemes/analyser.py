"""From a sung vocal to a mouth-shape track and an expression track.

A vowel-and-energy classifier, as the roadmap describes it (docs/PERSONA_ROADMAP.md, 5.2):

1. loudness decides between sound and silence, with the boundaries refined on a 5 ms grid;
2. sound that has a pitch is a vowel, told apart by its first two formants (linear prediction),
   or a nasal when it is quiet and dull;
3. sound without a pitch is a fricative, told apart by where its energy sits;
4. a short gap between two sounds is the closure of a stop, named after the burst that ends it.

What it cannot do, by construction: tell "m" from "n", "f" from "th", or see an "r" or an "l" as
anything but the vowel next to it. It never emits TH or RR. Formants of high notes (above about
400 Hz) are unreliable for any method, because the harmonics are too far apart to outline them.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from anyspeed_contracts import ContractError, ExpressionTrack, PitchTrack, VisemeCue, VisemeTrack

from . import dsp

HOP_S = 0.01                       # analysis step
EXPRESSION_HOP_S = 0.02            # step of the expression track
FINE_HOP_S = 0.005                 # grid on which sound/silence boundaries are refined

# Vowel targets: first and second formant of an adult male tract, in Hz (Peterson & Barney, 1952).
VOWEL_FORMANTS = {"aa": (730.0, 1090.0), "E": (530.0, 1840.0), "I": (270.0, 2290.0), "O": (500.0, 850.0), "U": (300.0, 870.0)}
VOWEL_IDS = tuple(VOWEL_FORMANTS)


@dataclass(frozen=True)
class Settings:
    """Thresholds of the classifier. The defaults are what the tests and the samples use."""

    silence_below_peak_db: float = 26.0     # quieter than the clip's loud level by this much is silence
    silence_floor_db: float = -58.0         # and anything below this is silence whatever the clip
    voiced_strength: float = 0.5            # autocorrelation peak that counts as pitched
    stop_gap_s: tuple[float, float] = (0.03, 0.14)   # a silence this long between two sounds is a stop's closure
    min_vowel_s: float = 0.05               # shorter vowel segments join their neighbour
    weight_floor: float = 0.5               # a vowel at the quietest audible level opens the mouth this much
    weight_step: float = 0.1                # a held vowel gets a new cue when its weight moved by this much
    female_tract: float = 1.17              # formant scale for the highest voices (lower ones scale less)
    nasal_mid_db: float = -15.0             # 600-2000 Hz against 0-600 Hz: below this a pitched sound is dull
    nasal_high_db: float = -33.0            # 2000-4500 Hz against 0-600 Hz: an "ee" has more than this, a hum less
    nasal_below_peak_db: float = 8.0        # and a nasal is this much quieter than the clip's loud level,
    nasal_dip_db: float = 5.0               # or this much quieter than the loudest sound within 150 ms of it
    min_other_s: float = 0.03               # shorter fricative or nasal slivers join their neighbour


def _mel(f: np.ndarray | float) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + np.asarray(f, dtype=np.float64) / 700.0)


def tract_scale(median_f0_hz: float, settings: Settings = Settings()) -> float:
    """How much higher this voice's formants sit than the reference tract, guessed from its pitch."""
    x = float(np.clip((median_f0_hz - 150.0) / (240.0 - 150.0), 0.0, 1.0))
    return 1.0 + (settings.female_tract - 1.0) * x * x * (3 - 2 * x)


def classify_vowels(f1: np.ndarray, f2: np.ndarray, scale: float) -> np.ndarray:
    """Index into VOWEL_IDS of the nearest vowel in (F1, F2), on a mel scale; -1 where a formant is missing."""
    targets = np.array([VOWEL_FORMANTS[v] for v in VOWEL_IDS])
    d1 = (_mel(f1 / scale)[:, None] - _mel(targets[:, 0])[None, :]) / 110.0
    d2 = (_mel(f2 / scale)[:, None] - _mel(targets[:, 1])[None, :]) / 220.0
    with np.errstate(invalid="ignore"):
        best = np.argmin(np.nan_to_num(d1**2 + d2**2, nan=np.inf), axis=1)
    return np.where(np.isfinite(f1) & np.isfinite(f2), best, -1)


def _fill_short(mask: np.ndarray, value: bool, max_len: int) -> np.ndarray:
    """Flip runs of ``value`` that are at most ``max_len`` frames long and not at an edge."""
    out = mask.copy()
    for a, b in dsp.runs(mask == value):
        if b - a <= max_len and a > 0 and b < len(mask):
            out[a:b] = not value
    return out


def _mode_filter(labels: list[str], width: int = 3) -> list[str]:
    half = width // 2
    out = list(labels)
    for i in range(len(labels)):
        window = labels[max(0, i - half) : i + half + 1]
        best = max(set(window), key=window.count)
        if window.count(best) > window.count(labels[i]):
            out[i] = best
    return out


def analyse(vocal, sample_rate: int, *, pitch: PitchTrack | None = None, settings: Settings = Settings()) -> tuple[VisemeTrack, ExpressionTrack]:
    """Mouth shapes and expression cues for one vocal.

    ``vocal``: mono float samples in -1..1 at ``sample_rate``. ``pitch``: the maqam engine's pitch
    track of the same vocal, when there is one; without it the analyser estimates the pitch itself.
    """
    x = dsp.to_mono(vocal)
    if sample_rate <= 0 or len(x) < int(0.05 * sample_rate):
        raise ContractError("a vocal needs a positive sample rate and at least 50 ms of audio")
    duration = len(x) / float(sample_rate)
    sr = dsp.ANALYSIS_RATE
    y = dsp.resample(x, int(sample_rate), sr)
    hop = int(HOP_S * sr)
    n = 1 + len(y) // hop
    times = np.arange(n) * HOP_S

    # --- loudness, and the sound / silence decision -------------------------------------------
    db = dsp.rms_db(dsp.frames(y, int(0.025 * sr), hop))
    audible = db[db > settings.silence_floor_db]
    n_expr = 1 + int(duration / EXPRESSION_HOP_S)
    if len(audible) == 0:                                              # nothing to sing to
        return (VisemeTrack(duration, (VisemeCue(0.0, "sil", 0.0),)),
                ExpressionTrack(EXPRESSION_HOP_S, (0.0,) * n_expr, (None,) * n_expr, ()))
    loud = float(np.percentile(audible, 95))
    threshold = max(loud - settings.silence_below_peak_db, settings.silence_floor_db)
    sound = _fill_short(_fill_short(db > threshold, True, 1), False, 1)
    level = np.clip((db - threshold) / max(loud - threshold, 1.0), 0.0, 1.0)

    # --- pitch and voicing -----------------------------------------------------------------------
    if pitch is not None and len(pitch.f0_hz) > 0:
        src = np.asarray(pitch.f0_hz, dtype=np.float64)
        f0 = src[np.clip(np.round(times / pitch.hop_s).astype(int), 0, len(src) - 1)]
        voiced = sound & (f0 > 0)
    else:
        f0, strength = dsp.f0_autocorr(y, sr, hop)
        f0, strength = f0[:n], strength[:n]
        voiced = _fill_short(_fill_short(sound & (strength > settings.voiced_strength), True, 2), False, 2) & sound
        f0 = np.where(voiced, dsp.median_filter(np.where(voiced, f0, np.nan), 5), 0.0)
        f0 = np.nan_to_num(f0)
    median_f0 = float(np.median(f0[voiced & (f0 > 0)])) if np.any(voiced & (f0 > 0)) else 0.0
    scale = tract_scale(median_f0, settings) if median_f0 > 0 else 1.0

    # --- what each frame sounds like -------------------------------------------------------------
    shares, centroid = dsp.band_shares(dsp.frames(y, int(0.025 * sr), hop), sr, (0.0, 600.0, 2000.0, 4500.0, 8001.0))
    fm = dsp.formants(y, sr, HOP_S)
    fm = np.pad(fm, ((0, max(0, n - len(fm))), (0, 0)), constant_values=np.nan)[:n]
    f1, f2 = fm[:, 0].copy(), fm[:, 1].copy()
    for a, b in dsp.runs(voiced):                                      # steady the formants inside each voiced stretch
        f1[a:b], f2[a:b] = dsp.median_filter(f1[a:b], 5), dsp.median_filter(f2[a:b], 5)
    vowel = classify_vowels(f1, f2, scale)

    labels = ["sil"] * n
    for i in np.flatnonzero(sound):
        if voiced[i]:
            labels[i] = VOWEL_IDS[vowel[i]] if vowel[i] >= 0 else "aa"
        elif shares[i, 3] > 0.55:
            labels[i] = "SS"
        elif shares[i, 2] > 0.5:
            labels[i] = "CH"
        else:
            labels[i] = "FF"

    # Nasals and hums: pitched, dull (a low first formant, little above 600 Hz, next to nothing above 2 kHz) and
    # clearly quieter than the clip's loud level or than the vowel right next to them. A soft "oo" lands here
    # too; both are a nearly closed mouth.
    with np.errstate(divide="ignore"):
        mid_db = 10.0 * np.log10((shares[:, 1] + dsp.EPS) / (shares[:, 0] + dsp.EPS))
        high_db = 10.0 * np.log10((shares[:, 2] + dsp.EPS) / (shares[:, 0] + dsp.EPS))
    around = np.lib.stride_tricks.sliding_window_view(np.pad(db, (15, 15), mode="edge"), 31).max(axis=1)   # loudest within 150 ms
    quiet = (db < loud - settings.nasal_below_peak_db) | (db < around - settings.nasal_dip_db)
    dull = (voiced & quiet & (mid_db < settings.nasal_mid_db) & (high_db < settings.nasal_high_db)
            & (np.nan_to_num(f1, nan=0.0) / scale < 340.0))
    for a, b in dsp.runs(dull):
        if b - a >= 3:
            labels[a:b] = ["nn"] * (b - a)
    # A held "oo" whose level wobbles around that limit must not flap between the two: the majority wins.
    for a, b in dsp.runs(np.array([lab in ("nn", "U") for lab in labels])):
        stretch = labels[a:b]
        if sum(1 for x, y in zip(stretch, stretch[1:]) if x != y) >= 2:
            labels[a:b] = [max(("nn", "U"), key=stretch.count)] * (b - a)

    # Stops: a short silence between two sounds, named after what follows it.
    lo, hi = settings.stop_gap_s
    for a, b in dsp.runs(~sound):
        if a == 0 or b >= n or not (lo <= (b - a) * HOP_S <= hi):
            continue
        after = labels[b]
        burst = after in ("SS", "CH", "FF") and all(lab not in ("SS", "CH", "FF") or j - b < 4 for j, lab in enumerate(labels[b : b + 8], start=b))
        if burst and centroid[b] > 3800.0:
            stop = "DD"
        elif burst and centroid[b] > 1500.0:
            stop = "kk"
        else:
            stop = "PP"
        labels[a:b] = [stop] * (b - a)
        if burst:                                                      # the burst belongs to the stop, not to a fricative
            j = b
            while j < n and j - b < 4 and labels[j] in ("SS", "CH", "FF"):
                labels[j] = stop
                j += 1

    labels = _mode_filter(labels, 3)

    # --- segments, with sound/silence boundaries moved to where the level actually crosses -------
    fine_hop = int(FINE_HOP_S * sr)
    fine_db = dsp.rms_db(dsp.frames(y, int(0.01 * sr), fine_hop))
    closed = {"sil", "PP", "DD", "kk"}

    def refine(t: float, rising: bool) -> float:
        k = int(round(t / FINE_HOP_S))
        best, best_d = t, 1e9
        for j in range(max(1, k - 6), min(len(fine_db), k + 7)):
            crossed = (fine_db[j - 1] <= threshold < fine_db[j]) if rising else (fine_db[j - 1] > threshold >= fine_db[j])
            if crossed and abs(j - k) < best_d:
                best, best_d = (j - 0.5) * FINE_HOP_S, abs(j - k)
        return best

    segments: list[list] = []                                          # [start, label, first frame, end frame]
    start = 0
    for i in range(1, n + 1):
        if i == n or labels[i] != labels[start]:
            segments.append([times[start], labels[start], start, i])
            start = i
    # A segment too short to see joins a neighbour: the one before it, or the one after when the mouth was closed before.
    def too_short(seg: list) -> bool:
        if seg[1] in closed:
            return False
        limit = settings.min_vowel_s if seg[1] in VOWEL_IDS else settings.min_other_s
        return (seg[3] - seg[2]) * HOP_S < limit - 1e-9

    kept: list[list] = []
    carry: list | None = None                                          # a short segment waiting to join the next one
    for seg in segments:
        if carry is not None:
            if seg[1] not in closed:
                seg = [carry[0], seg[1], carry[2], seg[3]]
            else:
                kept.append(carry)
            carry = None
        if kept and kept[-1][1] == seg[1]:
            kept[-1][3] = seg[3]
        elif too_short(seg) and kept and kept[-1][1] not in closed:
            kept[-1][3] = seg[3]
        elif too_short(seg):
            carry = seg
        else:
            kept.append(seg)
    if carry is not None:
        kept.append(carry)
    for prev, seg in zip(kept, kept[1:]):
        if (prev[1] in closed) != (seg[1] in closed):
            seg[0] = refine(seg[0], rising=prev[1] in closed)

    # --- cues ----------------------------------------------------------------------------------------
    def weight(label: str, a: int, b: int) -> float:
        if label == "sil":
            return 0.0
        if label not in VOWEL_IDS:
            return 1.0
        e = float(np.mean(level[a:max(b, a + 1)]))
        return round(settings.weight_floor + (1.0 - settings.weight_floor) * e, 2)

    cues: list[VisemeCue] = []

    def emit(t: float, label: str, w: float) -> None:
        t = round(min(max(t, 0.0), duration - 1e-3), 3)
        if cues and t <= cues[-1].t:
            return
        if cues and cues[-1].v == label and abs(cues[-1].w - w) < 1e-9:
            return
        cues.append(VisemeCue(t, label, w))

    step = int(round(0.06 / HOP_S))
    for seg in kept:
        t0, label, a, b = seg
        if not cues:
            t0 = 0.0 if a == 0 else t0
            if t0 > 0:
                cues.append(VisemeCue(0.0, "sil", 0.0))
        w = weight(label, a, min(b, a + 8))
        emit(t0, label, w)
        if label in VOWEL_IDS:                                         # follow the dynamics of a held vowel
            last = w
            for j in range(a + step, b - step + 1, step):
                wj = weight(label, j, min(b, j + step))
                if abs(wj - last) >= settings.weight_step:
                    emit(times[j], label, wj)
                    last = wj
    if not cues:
        cues.append(VisemeCue(0.0, "sil", 0.0))

    # --- expression: loudness, melody, note starts -----------------------------------------------------
    smooth = np.convolve(np.pad(level, (1, 1), mode="edge"), np.ones(3) / 3.0, mode="valid")
    idx = np.clip(np.round(np.arange(n_expr) * EXPRESSION_HOP_S / HOP_S).astype(int), 0, n - 1)
    energy = tuple(round(float(v), 3) for v in np.where(sound[idx], smooth[idx], 0.0))
    if median_f0 > 0:
        octaves = np.clip(np.log2(np.maximum(f0, 1e-6) / median_f0), -1.0, 1.0)
        melody = tuple(round(float(octaves[i]), 3) if voiced[i] and f0[i] > 0 else None for i in idx)
    else:
        melody = (None,) * n_expr
    onsets = _note_starts(voiced, f0, db, times)
    return VisemeTrack(duration, tuple(cues)), ExpressionTrack(EXPRESSION_HOP_S, energy, melody, tuple(onsets))


def _note_starts(voiced: np.ndarray, f0: np.ndarray, db: np.ndarray, times: np.ndarray) -> list[float]:
    """Where notes begin: the start of each pitched stretch, and each settled jump in pitch inside one."""
    out: list[float] = []
    for a, b in dsp.runs(voiced):
        if b - a < 6:
            continue
        out.append(float(times[a]))
        cents = 1200.0 * np.log2(np.maximum(f0[a:b], 1e-6))
        k = 5                                                          # compare 50 ms before with 50 ms after
        for i in range(k, (b - a) - k):
            before, after = np.median(cents[i - k : i]), np.median(cents[i : i + k])
            spread = max(np.ptp(cents[i - k : i]), np.ptp(cents[i : i + k]))
            if abs(after - before) > 80.0 and spread < 120.0 and times[a + i] - out[-1] >= 0.1:
                out.append(float(times[a + i]))
    return [round(t, 3) for t in sorted(out)]
