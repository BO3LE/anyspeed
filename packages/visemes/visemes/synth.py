"""A small formant synthesiser: sung syllables with known timing, for tests and development samples.

It is a source-filter model done additively: every harmonic of the pitch gets the amplitude the
vocal tract (a set of formant resonances) gives it. That makes the truth exact: the synthesiser
knows when each phoneme and note starts, which is what the analyser's tests and the lip-sync
timing measurement compare against. The result sounds like a synthetic vocalise, not like a
person, and is never presented as a voice conversion (the samples are labelled ``mock``).

A score is a list of ``(syllable, degree, beats)``:

- ``syllable``: phoneme letters, e.g. ``"la"``, ``"Sa"`` (S = "sh"), ``"m"`` (a hum); ``"-"`` is a
  rest and ``"_"`` holds the previous vowel on a new pitch (a melisma, no new attack);
- ``degree``: index into the scale (0 = tonic, the scale's length = an octave up); ``None`` for a rest;
- ``beats``: length in beats;
- an optional fourth value, the note's loudness 0..1 (default 1).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# Formant targets for an adult male tract (Hz), after Peterson & Barney (1952); a voice's own
# ``tract`` factor scales them (shorter tract, higher formants).
VOWELS = {
    "a": (730.0, 1090.0, 2440.0, 3400.0),
    "e": (530.0, 1840.0, 2480.0, 3500.0),
    "i": (270.0, 2290.0, 3010.0, 3600.0),
    "o": (500.0, 850.0, 2410.0, 3400.0),
    "u": (300.0, 870.0, 2240.0, 3300.0),
}
BANDWIDTHS = (70.0, 90.0, 130.0, 180.0)
# Voiced consonants: formants, level in dB, extra roll-off above 1 kHz in dB per octave, length in seconds.
SONORANTS = {
    "m": ((250.0, 1000.0, 2200.0, 3300.0), -9.0, 14.0, 0.075),
    "n": ((250.0, 1400.0, 2500.0, 3300.0), -9.0, 14.0, 0.075),
    "l": ((360.0, 1300.0, 2700.0, 3300.0), -4.0, 4.0, 0.06),
    "r": ((420.0, 1300.0, 1600.0, 3300.0), -4.0, 4.0, 0.06),
    "y": (VOWELS["i"], -3.0, 0.0, 0.06),
    "w": (VOWELS["u"], -3.0, 0.0, 0.06),
}
# Noise consonants: band centre (Hz), band width (Hz), level in dB, length in seconds.
FRICATIVES = {
    "s": (6200.0, 2600.0, -10.0, 0.11),
    "S": (3100.0, 1500.0, -8.0, 0.11),
    "f": (4200.0, 7000.0, -24.0, 0.10),
    "h": (1800.0, 3000.0, -24.0, 0.07),
}
# Stops: closure length, then a burst of noise (centre, width, level) of BURST_S.
STOPS = {
    "p": (0.065, (900.0, 1400.0, -22.0)),
    "b": (0.05, (900.0, 1400.0, -22.0)),
    "t": (0.065, (5200.0, 3000.0, -14.0)),
    "d": (0.05, (5200.0, 3000.0, -14.0)),
    "k": (0.065, (2400.0, 1600.0, -14.0)),
    "g": (0.05, (2400.0, 1600.0, -14.0)),
}
BURST_S = 0.014
#: The viseme each phoneme should show (Oculus set). Used as ground truth by tests and measurements.
PHONEME_VISEME = {
    "a": "aa", "e": "E", "i": "I", "o": "O", "u": "U",
    "m": "PP", "p": "PP", "b": "PP", "n": "nn", "l": "nn", "r": "RR", "y": "I", "w": "U",
    "s": "SS", "S": "CH", "f": "FF", "h": "sil", "t": "DD", "d": "DD", "k": "kk", "g": "kk", "-": "sil",
}
CONTROL_RATE = 1000         # envelopes and formants are computed at 1 kHz, then interpolated


@dataclass(frozen=True)
class Voice:
    """How a synthetic voice differs from the next one. Nothing here models a real person."""

    tonic_hz: float
    tract: float = 1.0               # formant scale: about 1.0 for a low male tract, 1.17 for a female one
    tilt: float = 1.2                # source roll-off, harmonic k gets k ** -tilt
    vibrato_hz: float = 5.5
    vibrato_cents: float = 28.0
    breath_db: float = -44.0         # level of the breath noise under the voiced sound
    seed: int = 1


@dataclass
class Truth:
    """What was sung, exactly: phoneme segments, notes and the audio's length."""

    duration_s: float
    segments: list[tuple[float, float, str]] = field(default_factory=list)   # start, end, phoneme ("-" for silence)
    notes: list[tuple[float, float, float]] = field(default_factory=list)    # start, end, f0 in Hz

    def to_dict(self) -> dict:
        return {
            "duration_s": round(self.duration_s, 4),
            "segments": [{"start_s": round(a, 4), "end_s": round(b, 4), "phoneme": p, "viseme": PHONEME_VISEME[p]} for a, b, p in self.segments],
            "notes": [{"start_s": round(a, 4), "end_s": round(b, 4), "f0_hz": round(f, 3)} for a, b, f in self.notes],
        }


def degree_hz(tonic_hz: float, scale_cents: tuple[float, ...], degree: int) -> float:
    octave, step = divmod(degree, len(scale_cents))
    return tonic_hz * 2.0 ** ((scale_cents[step] + 1200.0 * octave) / 1200.0)


def _smooth(x: np.ndarray, seconds: float) -> np.ndarray:
    """Moving Hann average: a step becomes an S-curve of that length, centred on the step."""
    n = max(3, int(seconds * CONTROL_RATE) | 1)
    w = np.hanning(n + 2)[1:-1]
    return np.convolve(np.pad(x, (n // 2, n // 2), mode="edge"), w / w.sum(), mode="valid")


def _band_noise(rng: np.random.Generator, n: int, sr: int, centre: float, width: float) -> np.ndarray:
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1.0 / sr)
    out = np.fft.irfft(spec * np.exp(-0.5 * ((f - centre) / (width / 2.0)) ** 2), n)
    return out / (np.sqrt(np.mean(out**2)) + 1e-12)


def synthesise(score, voice: Voice, *, scale_cents=(0.0, 200.0, 400.0, 500.0, 700.0, 900.0, 1100.0),
               bpm: float = 90.0, sample_rate: int = 44100, lead_s: float = 0.3, tail_s: float = 0.4,
               level_db: float = -3.0) -> tuple[np.ndarray, Truth]:
    """Render a score. Returns mono float32 audio in -1..1 and the exact truth of what it contains."""
    beat = 60.0 / bpm
    rng = np.random.default_rng(voice.seed)

    # 1. Lay the phonemes out in time.
    segs: list[dict] = []          # start, end, phoneme, f0
    notes: list[tuple[float, float, float]] = []
    t = lead_s
    last_vowel = "a"
    for entry in score:
        syllable, degree, beats = entry[0], entry[1], entry[2]
        loud = float(entry[3]) if len(entry) > 3 else 1.0
        length = beats * beat
        if syllable == "-":
            segs.append({"a": t, "b": t + length, "p": "-", "f0": 0.0})
            t += length
            continue
        f0 = degree_hz(voice.tonic_hz, tuple(scale_cents), int(degree))
        notes.append((t, t + length, f0))
        if syllable == "_":
            segs.append({"a": t, "b": t + length, "p": last_vowel, "f0": f0, "tie": True, "loud": loud})
            t += length
            continue
        nucleus = next((i for i, ph in enumerate(syllable) if ph in VOWELS), None)
        if nucleus is None:                                    # a syllabic consonant, e.g. a hum on "m"
            nucleus = len(syllable) - 1
        onset, coda = syllable[:nucleus], syllable[nucleus + 1:]

        def consonant(ph: str, at: float) -> float:
            if ph in STOPS:
                closure, _ = STOPS[ph]
                segs.append({"a": at, "b": at + closure, "p": ph, "f0": 0.0, "part": "closure"})
                segs.append({"a": at + closure, "b": at + closure + BURST_S, "p": ph, "f0": 0.0, "part": "burst"})
                return at + closure + BURST_S
            length_c = FRICATIVES[ph][3] if ph in FRICATIVES else SONORANTS[ph][3]
            segs.append({"a": at, "b": at + length_c, "p": ph, "f0": f0 if ph in SONORANTS else 0.0, "loud": loud})
            return at + length_c

        cursor = t
        for ph in onset:
            cursor = consonant(ph, cursor)
        coda_len = sum((STOPS[ph][0] + BURST_S) if ph in STOPS else (FRICATIVES[ph][3] if ph in FRICATIVES else SONORANTS[ph][3]) for ph in coda)
        end_nucleus = max(cursor + 0.05, t + length - coda_len)
        ph = syllable[nucleus]
        segs.append({"a": cursor, "b": end_nucleus, "p": ph, "f0": f0, "loud": loud})
        if ph in VOWELS:
            last_vowel = ph
        cursor = end_nucleus
        for ph in coda:
            cursor = consonant(ph, cursor)
        t = max(t + length, cursor)
    duration = t + tail_s

    # 2. Control-rate curves: pitch, voiced level, formants, extra roll-off.
    n_ctl = int(math.ceil(duration * CONTROL_RATE)) + 1
    tc = np.arange(n_ctl) / CONTROL_RATE
    f0 = np.zeros(n_ctl)
    gain = np.zeros(n_ctl)
    rolloff = np.zeros(n_ctl)
    fmt = np.tile(np.array(VOWELS["a"]) * voice.tract, (n_ctl, 1))
    vib = np.zeros(n_ctl)
    last_f0 = voice.tonic_hz
    held = 0.0
    for s in segs:
        i0, i1 = int(round(s["a"] * CONTROL_RATE)), int(round(s["b"] * CONTROL_RATE))
        ph = s["p"]
        if s["f0"] > 0:
            last_f0 = s["f0"]
        f0[i0:i1] = last_f0
        if ph in VOWELS:
            fmt[i0:i1] = np.array(VOWELS[ph]) * voice.tract
            gain[i0:i1] = s.get("loud", 1.0)
            held = held if s.get("tie") else 0.0
            local = held + (tc[i0:i1] - s["a"])
            vib[i0:i1] = np.clip((local - 0.18) / 0.25, 0.0, 1.0)       # vibrato grows in on a held note
            held = held + (s["b"] - s["a"])
        elif ph in SONORANTS:
            f, level, roll, _ = SONORANTS[ph]
            fmt[i0:i1] = np.array(f) * voice.tract
            gain[i0:i1] = s.get("loud", 1.0) * 10 ** (level / 20.0)
            rolloff[i0:i1] = roll
            held = 0.0
        else:
            held = 0.0
            if i0 > 0:
                fmt[i0:i1] = fmt[i0 - 1]
    first_f0 = next((s["f0"] for s in segs if s["f0"] > 0), voice.tonic_hz)
    f0[: int(round(segs[0]["a"] * CONTROL_RATE)) if segs else n_ctl] = first_f0
    f0[f0 <= 0] = last_f0                                                                   # the tail after the last note
    fmt = np.stack([_smooth(fmt[:, k], 0.05) for k in range(fmt.shape[1])], axis=1)
    gain = _smooth(gain, 0.036)
    rolloff = _smooth(rolloff, 0.03)
    drift = _smooth(rng.standard_normal(n_ctl), 0.4) * 6.0                                  # cents, slow
    f0 = np.exp(_smooth(np.log(f0), 0.05)) * 2.0 ** ((_smooth(vib, 0.1) * voice.vibrato_cents * np.sin(2 * np.pi * voice.vibrato_hz * tc) + drift) / 1200.0)

    # 3. Voiced part: one sine per harmonic, weighted by the source roll-off and the formant resonances.
    n = int(round(duration * sample_rate))
    ts = np.arange(n) / sample_rate
    f0_audio = np.interp(ts, tc, f0)
    phase = 2 * np.pi * np.cumsum(f0_audio) / sample_rate
    out = np.zeros(n)
    top = min(0.45 * sample_rate, 11000.0)
    bw = np.array(BANDWIDTHS) * voice.tract
    for k in range(1, int(top / max(f0.min(), 40.0)) + 1):
        fk = k * f0
        if fk.min() >= top:
            break
        amp = gain * k ** (-voice.tilt)
        for j in range(fmt.shape[1]):
            fj, bj = fmt[:, j], bw[j] / 2.0
            amp = amp * (fj**2 + bj**2) / np.sqrt(((fk - fj) ** 2 + bj**2) * ((fk + fj) ** 2 + bj**2))
        amp = amp * 10 ** (-rolloff * np.log2(np.maximum(fk, 1000.0) / 1000.0) / 20.0)
        amp[fk >= top] = 0.0
        out += np.interp(ts, tc, amp) * np.sin(k * phase + rng.uniform(0, 2 * np.pi))
    peak = np.max(np.abs(out)) + 1e-12
    out /= peak
    out += np.interp(ts, tc, gain) * _band_noise(rng, n, sample_rate, 2500.0, 5000.0) * 10 ** (voice.breath_db / 20.0)

    # 4. Noise consonants and stop bursts.
    edge = 0.008
    for s in segs:
        ph = s["p"]
        if ph in FRICATIVES:
            centre, width, level, _ = FRICATIVES[ph]
        elif ph in STOPS and s.get("part") == "burst":
            centre, width, level = STOPS[ph][1]
        else:
            continue
        i0, i1 = int(round(s["a"] * sample_rate)), int(round(s["b"] * sample_rate))
        m = i1 - i0
        ramp = min(int(edge * sample_rate), m // 2)
        env = np.ones(m)
        if ramp > 0:
            r = 0.5 * (1 - np.cos(np.pi * (np.arange(ramp) + 0.5) / ramp))
            env[:ramp], env[-ramp:] = r, r[::-1]
        out[i0:i1] += env * _band_noise(rng, m, sample_rate, centre, width) * 10 ** (level / 20.0)

    out *= 10 ** (level_db / 20.0) / (np.max(np.abs(out)) + 1e-12)

    # 5. The truth: contiguous segments covering the whole clip, silence included.
    truth = Truth(duration_s=n / sample_rate, notes=notes)
    cursor = 0.0
    for s in segs:
        if s.get("part") == "burst":
            continue
        a, p = s["a"], s["p"]
        b = s["b"] + (BURST_S if s.get("part") == "closure" else 0.0)
        if a > cursor + 1e-9:
            _append(truth.segments, cursor, a, "-")
        _append(truth.segments, a, b, p)
        cursor = b
    if cursor < truth.duration_s:
        _append(truth.segments, cursor, truth.duration_s, "-")
    return out.astype(np.float32), truth


def _append(segments: list[tuple[float, float, str]], a: float, b: float, phoneme: str) -> None:
    """Add a segment, joining it to the previous one when the phoneme carries on."""
    if segments and segments[-1][2] == phoneme and abs(segments[-1][1] - a) < 1e-9:
        segments[-1] = (segments[-1][0], b, phoneme)
    else:
        segments.append((a, b, phoneme))
