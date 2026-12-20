"""A synthetic singing voice whose notes are known exactly.

The engine's tests and evaluation cannot use recordings (nothing may be downloaded, and no
library song may be modified), so they sing their own: a source-filter voice. A glottal pulse
train (Rosenberg pulse, differentiated for lip radiation) at a moving pitch excites a cascade
of formant resonators that changes with the vowel. The pitch curve has what a tuner has to
survive: glides between notes, vibrato that sets in after the note starts, a slow drift, a
little jitter, and a singer's intonation error on each note.

It is a test signal, not a model of any person: formant values are generic textbook-range
numbers picked for this file, and the melodies in ``MELODIES`` were written for it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import lfilter, resample_poly

__all__ = ["MELODIES", "VOICES", "Melody", "SungNote", "Truth", "Voice", "render", "render_melody", "steady_vowel"]

# Formant frequencies (Hz) and bandwidths (Hz) per vowel for the "low" tract; a voice scales them.
_VOWELS = {
    "a": ((730, 1090, 2440, 3400, 4500), (90, 110, 140, 180, 250)),
    "e": ((530, 1840, 2480, 3500, 4500), (70, 100, 140, 180, 250)),
    "i": ((290, 2250, 2890, 3600, 4500), (60, 100, 150, 180, 250)),
    "o": ((500, 880, 2540, 3400, 4500), (80, 100, 140, 180, 250)),
    "u": ((320, 870, 2250, 3300, 4500), (70, 100, 140, 180, 250)),
}


@dataclass(frozen=True)
class Voice:
    """How a test singer sings. ``formant_scale`` shortens the vocal tract (higher formants)."""

    id: str
    formant_scale: float = 1.0
    vibrato_hz: float = 5.5
    vibrato_cents: float = 35.0          # peak deviation
    vibrato_onset_s: float = 0.18        # vibrato starts this long into a note and fades in
    glide_s: float = 0.07                # time to slide from one note to the next
    intonation_cents: float = 8.0        # standard deviation of each note's centre error
    drift_cents: float = 4.0             # slow wander of the pitch
    jitter_cents: float = 1.5            # fast random wobble
    breath: float = 0.012                # aspiration noise, relative to the voiced level
    open_quotient: float = 0.6


VOICES = {
    "bass": Voice("bass", formant_scale=0.94, vibrato_hz=5.2, vibrato_cents=30.0, glide_s=0.08),
    "tenor": Voice("tenor", formant_scale=1.0, vibrato_hz=5.6, vibrato_cents=40.0, glide_s=0.07),
    "alto": Voice("alto", formant_scale=1.12, vibrato_hz=5.8, vibrato_cents=35.0, glide_s=0.06),
    "soprano": Voice("soprano", formant_scale=1.18, vibrato_hz=6.1, vibrato_cents=45.0, glide_s=0.06),
}


@dataclass(frozen=True)
class SungNote:
    """One intended note: ``cents`` above the tonic (may be negative or above 1200)."""

    start_s: float
    dur_s: float
    cents: float
    degree: int | None = None            # index of the source scale degree, when the melody knows it
    vowel: str = "a"
    tied: bool = True                    # False: a short silence before this note

    @property
    def end_s(self) -> float:
        return self.start_s + self.dur_s


@dataclass
class Truth:
    """What was really sung. ``f0_hz`` is the exact pitch every ``hop_s`` (0 in silences);
    ``centres_cents[i]`` is note ``i``'s true centre above the tonic, intonation error included."""

    tonic_hz: float
    sample_rate: int
    hop_s: float
    f0_hz: np.ndarray
    notes: list[SungNote]
    centres_cents: list[float]
    voice: Voice
    mode: str | None = None
    name: str = ""
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Melody:
    """A melody as scale steps: (degree index counted from the tonic, may run below 0 or above 6;
    length in beats). ``None`` as a degree is a rest."""

    id: str
    mode: str
    steps: tuple[tuple[int | None, float], ...]
    about: str = ""


# Original melodies written for these tests. Degrees index the source scale (0 = tonic, 7 = the
# tonic an octave up, -1 = the seventh below).
MELODIES = {
    "arch": Melody("arch", "major", (
        (0, 1), (1, 1), (2, 1), (4, 2), (3, 1), (2, 1), (1, 1), (0, 2), (None, 1),
        (4, 1), (5, 1), (4, 1), (2, 2), (3, 1), (1, 1), (6, 1), (7, 2), (None, 1),
        (5, 1), (4, 1), (3, 1), (2, 1), (1, 1.5), (-1, 0.5), (0, 3)),
        "stepwise arch with a leap to the octave; ends on the tonic"),
    "lament": Melody("lament", "minor", (
        (4, 2), (3, 1), (2, 1), (1, 1), (0, 2), (None, 1), (2, 1), (3, 1), (4, 1), (5, 1.5), (4, 0.5), (2, 2),
        (None, 1), (6, 1), (5, 1), (4, 1), (3, 1), (2, 1), (1, 1), (0, 1), (-1, 1), (0, 3)),
        "starts on the fifth, falls to the tonic, climbs to the seventh, ends on the tonic"),
    "call": Melody("call", "major", (
        (0, 1.5), (2, 0.5), (4, 1), (4, 1), (5, 1), (4, 1), (2, 2), (None, 1),
        (3, 1), (3, 0.5), (2, 0.5), (1, 1), (1, 1), (2, 1), (0, 2), (None, 1),
        (4, 1), (7, 1.5), (6, 0.5), (5, 1), (4, 1), (3, 1), (1, 1), (0, 3)),
        "triadic opening, repeated notes, octave leap; ends on the tonic"),
    "sway": Melody("sway", "minor", (
        (0, 1), (2, 1), (1, 1), (3, 1), (2, 1), (4, 2), (None, 1), (5, 1), (4, 1), (6, 1), (4, 1), (3, 1), (2, 2),
        (None, 1), (1, 1), (2, 0.5), (1, 0.5), (0, 1), (-2, 1), (-1, 1), (0, 3)),
        "thirds rocking upward, dips below the tonic; ends on the tonic"),
    "melisma": Melody("melisma", "minor", (
        (4, 1.5), (5, 0.25), (4, 0.25), (3, 0.25), (4, 0.25), (2, 1), (3, 0.25), (2, 0.25), (1, 0.25), (2, 0.25),
        (0, 1.5), (None, 0.5), (0, 0.25), (1, 0.25), (2, 0.25), (3, 0.25), (4, 0.25), (5, 0.25), (6, 0.25), (7, 0.25),
        (6, 0.25), (5, 0.25), (4, 0.25), (3, 0.25), (2, 0.5), (1, 0.5), (0, 3)),
        "long notes joined by runs of quarter-beat notes, the kind a segmenter finds hard"),
    "open": Melody("open", "major", (
        (2, 1), (4, 1), (5, 1), (4, 2), (None, 1), (6, 1), (5, 1), (4, 1), (3, 1), (2, 1), (4, 3)),
        "never touches the tonic for long and ends on the fifth: a hard case for tonic detection"),
}


def _degree_cents(scale: tuple[float, ...], degree: int) -> float:
    octave, index = divmod(degree, len(scale))
    return 1200.0 * octave + scale[index]


def melody_notes(melody: Melody, scale: tuple[float, ...], *, tempo_bpm: float = 80.0, vowels: str = "aeiou") -> list[SungNote]:
    """Lay a melody out in time on ``scale`` (seven degrees in cents)."""
    beat = 60.0 / tempo_bpm
    notes: list[SungNote] = []
    t = 0.15
    rest_before = True
    k = 0
    for degree, beats in melody.steps:
        dur = beats * beat
        if degree is None:
            rest_before = True
        else:
            notes.append(SungNote(t, dur, _degree_cents(scale, degree), degree=degree % len(scale),
                                  vowel=vowels[k % len(vowels)], tied=not rest_before))
            rest_before = False
            k += 1
        t += dur
    return notes


def _smoothstep(u: np.ndarray) -> np.ndarray:
    u = np.clip(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def _lowpass_noise(rng: np.random.Generator, n: int, rate: float, cutoff_hz: float) -> np.ndarray:
    """Unit-variance noise below ``cutoff_hz``."""
    a = math.exp(-2.0 * math.pi * cutoff_hz / rate)
    y = lfilter([1.0 - a], [1.0, -a], rng.standard_normal(n + int(rate)))[int(rate):]
    return y / (np.std(y) + 1e-12)


def _resonator(x: np.ndarray, freq: float, bandwidth: float, rate: float) -> np.ndarray:
    r = math.exp(-math.pi * bandwidth / rate)
    theta = 2.0 * math.pi * freq / rate
    a1, a2 = -2.0 * r * math.cos(theta), r * r
    return lfilter([1.0 + a1 + a2], [1.0, a1, a2], x)        # unity gain at 0 Hz


def _tract(source: np.ndarray, vowel: str, scale: float, rate: float) -> np.ndarray:
    freqs, widths = _VOWELS[vowel]
    y = source
    for f, b in zip(freqs, widths):
        if f * scale < 0.45 * rate:
            y = _resonator(y, f * scale, b, rate)
    return y


def render(notes: list[SungNote], tonic_hz: float, sample_rate: int, *, voice: Voice = VOICES["tenor"],
           seed: int = 0, hop_s: float = 0.005, tail_s: float = 0.25, mode: str | None = None, name: str = "") -> tuple[np.ndarray, Truth]:
    """Sing ``notes``. Returns (float32 mono audio in -1..1, the truth about what was sung)."""
    if not notes:
        raise ValueError("nothing to sing")
    rng = np.random.default_rng(seed)
    over = max(1, int(math.ceil(88200 / sample_rate)))          # synthesise above 88 kHz, then decimate
    rate = sample_rate * over
    total_s = max(n.end_s for n in notes) + tail_s
    n = int(round(total_s * rate))
    t = np.arange(n) / rate
    notes = sorted(notes, key=lambda nn: nn.start_s)
    centres = [nn.cents + float(rng.normal(0.0, voice.intonation_cents)) for nn in notes]

    # pitch in cents above the tonic: held centres joined by glides
    cents = np.full(n, centres[0])
    voiced = np.zeros(n, dtype=bool)
    vib_depth = np.zeros(n)
    for i, nn in enumerate(notes):
        a, b = int(round(nn.start_s * rate)), min(n, int(round(nn.end_s * rate)))
        tied_next = i + 1 < len(notes) and notes[i + 1].tied and abs(notes[i + 1].start_s - nn.end_s) < 1e-6
        if not tied_next:
            b = max(a + 1, b - int(0.06 * rate))                 # leave a breath before a rest
        voiced[a:b] = True
        cents[a:] = centres[i]
        if nn.tied and i > 0:
            g = min(voice.glide_s, 0.6 * nn.dur_s, 0.6 * notes[i - 1].dur_s)
            ga, gb = int(round((nn.start_s - g / 2) * rate)), int(round((nn.start_s + g / 2) * rate))
            ga, gb = max(0, ga), min(n, gb)
            cents[ga:gb] = centres[i - 1] + (centres[i] - centres[i - 1]) * _smoothstep((np.arange(ga, gb) - ga) / max(1, gb - ga))
        elif not nn.tied:
            # a scoop into a note that follows a silence
            s = int(0.05 * rate)
            cents[a:a + s] = centres[i] - 40.0 * (1.0 - _smoothstep(np.arange(min(s, n - a)) / s))
        if nn.dur_s > voice.vibrato_onset_s + 0.12:
            va = a + int(voice.vibrato_onset_s * rate)
            ramp = _smoothstep((np.arange(va, b) - va) / (0.15 * rate))
            vib_depth[va:b] = voice.vibrato_cents * ramp
    vib_rate = voice.vibrato_hz * (1.0 + 0.03 * _lowpass_noise(rng, n, rate, 1.0))
    vib_phase = 2.0 * math.pi * np.cumsum(vib_rate) / rate + rng.uniform(0, 2 * math.pi)
    cents = (cents + vib_depth * np.sin(vib_phase)
             + voice.drift_cents * _lowpass_noise(rng, n, rate, 0.7)
             + voice.jitter_cents * _lowpass_noise(rng, n, rate, 25.0))
    f0 = tonic_hz * 2.0 ** (cents / 1200.0)

    # glottal source: Rosenberg pulse from the running phase, then lip radiation (a difference)
    phase = np.cumsum(f0) / rate
    u = phase - np.floor(phase)
    tp = 0.67 * voice.open_quotient
    tn = voice.open_quotient - tp
    flow = np.where(u < tp, 0.5 * (1.0 - np.cos(math.pi * u / tp)),
                    np.where(u < tp + tn, np.cos(0.5 * math.pi * (u - tp) / tn), 0.0))
    source = np.diff(flow, prepend=flow[0]) * (rate / 2000.0)
    source = source + voice.breath * rng.standard_normal(n) * (0.4 + 0.6 * flow)

    # loudness: every phrase fades in and out, a tied note only dips a little
    amp = np.zeros(n)
    for i, nn in enumerate(notes):
        a, b = int(round(nn.start_s * rate)), min(n, int(round(nn.end_s * rate)))
        level = 0.85 + 0.15 * math.sin(1.7 * i)
        amp[a:b] = level
    amp *= voiced
    kernel = np.hanning(int(0.05 * rate) | 1)
    amp = np.convolve(amp, kernel / kernel.sum(), mode="same")

    # vocal tract: one filter per vowel in use, cross-faded where the vowel changes
    out = np.zeros(n)
    used = sorted({nn.vowel for nn in notes})
    for vowel in used:
        weight = np.zeros(n)
        for nn in notes:
            if nn.vowel == vowel:
                weight[int(round(nn.start_s * rate)):min(n, int(round(nn.end_s * rate)))] = 1.0
        if len(used) > 1:
            fade = np.hanning(int(0.04 * rate) | 1)
            weight = np.convolve(weight, fade / fade.sum(), mode="same")
        else:
            weight[:] = 1.0
        out += weight * _tract(source, vowel, voice.formant_scale, rate)
    out *= amp
    if over > 1:
        out = resample_poly(out, 1, over)
    peak = float(np.max(np.abs(out))) or 1.0
    audio = (0.7 * out / peak).astype(np.float32)

    n_frames = int(math.floor(len(audio) / sample_rate / hop_s)) + 1
    at = np.minimum(np.round(np.arange(n_frames) * hop_s * rate).astype(int), n - 1)
    truth = Truth(tonic_hz=tonic_hz, sample_rate=sample_rate, hop_s=hop_s, f0_hz=np.where(voiced[at], f0[at], 0.0),
                  notes=notes, centres_cents=centres, voice=voice, mode=mode, name=name)
    return audio, truth


def render_melody(melody_id: str, tonic_hz: float, sample_rate: int, *, voice: str | Voice = "tenor", scale: tuple[float, ...] | None = None,
                  mode: str | None = None, tempo_bpm: float = 80.0, seed: int = 0) -> tuple[np.ndarray, Truth]:
    """Sing one of ``MELODIES`` in its own mode, or on any seven-degree ``scale`` (cents)."""
    from .specs import source_modes

    melody = MELODIES[melody_id]
    mode = mode or melody.mode
    if scale is None:
        scale = source_modes()[mode].degrees_cents
    voice_obj = VOICES[voice] if isinstance(voice, str) else voice
    notes = melody_notes(melody, tuple(scale), tempo_bpm=tempo_bpm)
    return render(notes, tonic_hz, sample_rate, voice=voice_obj, seed=seed, mode=mode,
                  name=f"{melody_id}-{mode}-{voice_obj.id}-{tonic_hz:.1f}Hz")


def steady_vowel(f0_hz: float, sample_rate: int, *, vowel: str = "a", voice: str | Voice = "tenor", dur_s: float = 1.5,
                 seed: int = 0) -> tuple[np.ndarray, Truth, tuple[float, ...]]:
    """One held vowel, for the formant test. Also returns the formant frequencies that were used."""
    voice_obj = VOICES[voice] if isinstance(voice, str) else voice
    audio, truth = render([SungNote(0.1, dur_s, 0.0, degree=0, vowel=vowel, tied=False)], f0_hz, sample_rate, voice=voice_obj, seed=seed,
                          name=f"vowel-{vowel}-{voice_obj.id}")
    formants = tuple(f * voice_obj.formant_scale for f in _VOWELS[vowel][0])
    return audio, truth, formants
