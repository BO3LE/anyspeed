"""The local provider: a free timbre change, not a voice conversion.

It moves the formants (the resonances that make a voice sound larger or smaller), tilts the
spectrum (warmer or brighter) and can transpose the pitch, with a short-time Fourier transform in
NumPy. The melody, the words and the performance stay the singer's own: what comes out is the same
voice with a different colour. Every result is labelled ``local`` and the page says so.

Method:

1. the spectral envelope of each frame is estimated by cepstral smoothing;
2. the envelope is stretched along the frequency axis by ``formant_ratio`` and the frame's
   magnitudes are corrected to the new envelope, phases untouched;
3. a tilt of ``tilt_db_per_octave`` around 1 kHz is applied;
4. if ``pitch_semitones`` is not 0, the signal is first transposed with a phase vocoder and the
   formant correction also undoes the formant move that the transposition caused.

A transposition other than 0 or a whole octave takes the vocal out of the song's key, so the
personas ship with 0.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import numpy as np

from anyspeed_contracts import Conversion, Persona

from .. import audio
from ..personas import PersonaStore
from .base import UNAVAILABLE, ProviderError, VoiceSignature

MODEL = "stft-formant/1"
N_FFT = 2048
HOP = 512
LIFTER = 40                      # cepstral smoothing: keeps the envelope, drops the harmonics (for f0 up to about 1 kHz)
MAX_GAIN_DB = 24.0
_WINDOW = np.hanning(N_FFT + 1)[:-1]


def _stft(x: np.ndarray) -> np.ndarray:
    pad = N_FFT // 2
    padded = np.concatenate([np.zeros(pad), np.asarray(x, dtype=np.float64), np.zeros(pad + N_FFT)])
    frames = 1 + (len(padded) - N_FFT) // HOP
    index = np.arange(N_FFT)[None, :] + HOP * np.arange(frames)[:, None]
    return np.fft.rfft(padded[index] * _WINDOW, axis=1)


def _istft(spectrum: np.ndarray, length: int) -> np.ndarray:
    pad = N_FFT // 2
    frames = np.fft.irfft(spectrum, n=N_FFT, axis=1) * _WINDOW
    total = N_FFT + HOP * (len(frames) - 1)
    out = np.zeros(total)
    norm = np.zeros(total)
    window_sq = _WINDOW ** 2
    for i, frame in enumerate(frames):
        out[i * HOP:i * HOP + N_FFT] += frame
        norm[i * HOP:i * HOP + N_FFT] += window_sq
    out /= np.maximum(norm, 1e-8)
    out = out[pad:pad + length]
    if len(out) < length:
        out = np.concatenate([out, np.zeros(length - len(out))])
    return out


def _envelope(magnitude: np.ndarray) -> np.ndarray:
    cepstrum = np.fft.irfft(np.log(np.maximum(magnitude, 1e-8)), n=N_FFT, axis=1)
    lifter = np.zeros(N_FFT)
    lifter[:LIFTER] = 1.0
    lifter[-LIFTER + 1:] = 1.0
    return np.exp(np.fft.rfft(cepstrum * lifter, axis=1).real)


def _warp(envelope: np.ndarray, ratio: float) -> np.ndarray:
    """The envelope stretched along frequency: a formant at f moves to f * ratio."""
    bins = envelope.shape[1]
    position = np.clip(np.arange(bins) / ratio, 0, bins - 1)
    low = np.floor(position).astype(int)
    high = np.minimum(low + 1, bins - 1)
    frac = position - low
    return envelope[:, low] * (1.0 - frac) + envelope[:, high] * frac


def _time_stretch(spectrum: np.ndarray, rate: float) -> np.ndarray:
    """Phase vocoder: play the frames ``rate`` times as fast (rate < 1 makes the sound longer)."""
    frames, bins = spectrum.shape
    steps = np.arange(0, frames - 1, rate)
    advance = 2 * np.pi * HOP * np.arange(bins) / N_FFT
    phase = np.angle(spectrum[0])
    out = np.empty((len(steps), bins), dtype=complex)
    magnitude = np.abs(spectrum)
    angle = np.angle(spectrum)
    for t, step in enumerate(steps):
        i = int(step)
        frac = step - i
        out[t] = ((1 - frac) * magnitude[i] + frac * magnitude[i + 1]) * np.exp(1j * phase)
        delta = angle[i + 1] - angle[i] - advance
        delta -= 2 * np.pi * np.round(delta / (2 * np.pi))
        phase = phase + advance + delta
    return out


def transpose(x: np.ndarray, semitones: float) -> np.ndarray:
    """Pitch up or down by ``semitones`` at unchanged length. Formants move with the pitch."""
    if abs(semitones) < 1e-9:
        return np.asarray(x, dtype=np.float64)
    ratio = 2.0 ** (semitones / 12.0)
    stretched_length = int(round(len(x) * ratio))
    stretched = _istft(_time_stretch(_stft(x), 1.0 / ratio), stretched_length)
    # reading the longer (or shorter) signal back at the original rate transposes it
    shifted = audio.resample(stretched, int(round(audio.SR * ratio)), audio.SR)
    return audio.fit_length(shifted, len(x)).astype(np.float64)


def change_timbre(x: np.ndarray, *, pitch_semitones: float = 0.0, formant_ratio: float = 1.0,
                  tilt_db_per_octave: float = 0.0, sample_rate: int = audio.SR) -> np.ndarray:
    """Apply the timbre change to a mono vocal. The result has the input's length and level."""
    x = np.asarray(x, dtype=np.float64).reshape(-1)
    if len(x) == 0:
        return x.astype(np.float32)
    pitch_ratio = 2.0 ** (pitch_semitones / 12.0)
    y = transpose(x, pitch_semitones)
    spectrum = _stft(y)
    # the transposition moved the formants by pitch_ratio; aim for formant_ratio relative to the original
    warp = formant_ratio / pitch_ratio
    gain = np.ones(spectrum.shape[1])[None, :]
    if abs(warp - 1.0) > 1e-9:
        envelope = _envelope(np.abs(spectrum))
        limit = 10.0 ** (MAX_GAIN_DB / 20.0)
        gain = np.clip(_warp(envelope, warp) / np.maximum(envelope, 1e-8), 1.0 / limit, limit)
    if abs(tilt_db_per_octave) > 1e-9:
        frequency = np.maximum(np.arange(spectrum.shape[1]) * sample_rate / N_FFT, 100.0)
        gain = gain * (10.0 ** (tilt_db_per_octave * np.log2(frequency / 1000.0) / 20.0))[None, :]
    out = _istft(spectrum * gain, len(x))
    level_in, level_out = audio.rms(x), audio.rms(out)
    if level_out > 1e-9:
        out = out * (level_in / level_out)
    peak = float(np.max(np.abs(out)))
    if peak > 0.98:
        out = out * (0.98 / peak)
    return out.astype(np.float32)


class LocalDspProvider:
    name = "local-dsp"

    def __init__(self, personas: PersonaStore, work_dir: Path):
        self._personas = personas
        self._work_dir = Path(work_dir)

    def available(self) -> bool:
        return True

    def unavailable_reason(self) -> str | None:
        return None

    def estimate_credits(self, seconds: float) -> int:
        return 0

    def _settings(self, persona: Persona) -> dict | None:
        entry = self._personas.voice_entry(persona.id, "local-dsp")
        if entry is None:
            return None
        return {"pitch_semitones": float(entry.get("pitch_semitones", 0.0)), "formant_ratio": float(entry.get("formant_ratio", 1.0)),
                "tilt_db_per_octave": float(entry.get("tilt_db_per_octave", 0.0))}

    def readiness(self, persona: Persona) -> tuple[bool, str | None]:
        if self._settings(persona) is None:
            return False, f"personas/{persona.id}/voice.json has no usable local-dsp entry"
        return True, None

    def signature(self, persona: Persona) -> VoiceSignature | None:
        settings = self._settings(persona)
        return None if settings is None else VoiceSignature("local-dsp", MODEL, None, "timbre", settings)

    def convert(self, vocal_path: str, persona: Persona, *, seed: int) -> Conversion:
        signature = self.signature(persona)
        if signature is None:
            raise ProviderError(UNAVAILABLE, f"personas/{persona.id}/voice.json has no usable local-dsp entry")
        vocal = audio.load_vocal(vocal_path)
        out = change_timbre(vocal, **signature.parameters)
        self._work_dir.mkdir(parents=True, exist_ok=True)
        path = self._work_dir / f"local-{uuid.uuid4().hex}.wav"
        audio.write_wav(path, out)
        return Conversion(audio_path=str(path), provider="local-dsp", origin="local", seconds=len(out) / audio.SR,
                          cache_key=signature.key(vocal_path, seed), credits_estimated=0, credits_charged=0,
                          model=MODEL, voice_id=None, seed=int(seed))
