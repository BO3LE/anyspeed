"""The mock provider: deterministic development data, never a voice conversion.

It returns the vocal it was given with a slow tremolo whose rate belongs to the persona, so that
performances for different personas can be told apart by ear while the mouth still follows the
same words. Every result is labelled ``mock``.
"""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import numpy as np

from anyspeed_contracts import Conversion, Persona

from .. import audio
from ..personas import PersonaStore
from .base import VoiceSignature

MODEL = "mock-tremolo/1"
DEPTH = 0.25


class MockProvider:
    name = "mock"

    def __init__(self, personas: PersonaStore, work_dir: Path):
        self._personas = personas
        self._work_dir = Path(work_dir)

    def available(self) -> bool:
        return True

    def unavailable_reason(self) -> str | None:
        return None

    def estimate_credits(self, seconds: float) -> int:
        return 0

    def readiness(self, persona: Persona) -> tuple[bool, str | None]:
        return True, None

    def _tremolo_hz(self, persona: Persona) -> float:
        entry = self._personas.voice_entry(persona.id, "mock") or {}
        rate = entry.get("tremolo_hz")
        if isinstance(rate, (int, float)) and not isinstance(rate, bool) and 0.5 <= rate <= 12:
            return float(rate)
        digest = hashlib.sha256(persona.id.encode("utf-8")).digest()
        return 4.0 + (digest[0] % 30) / 10.0

    def signature(self, persona: Persona) -> VoiceSignature:
        return VoiceSignature("mock", MODEL, None, "mock", {"tremolo_hz": self._tremolo_hz(persona), "depth": DEPTH})

    def convert(self, vocal_path: str, persona: Persona, *, seed: int) -> Conversion:
        signature = self.signature(persona)
        vocal = audio.load_vocal(vocal_path)
        t = np.arange(len(vocal)) / audio.SR
        phase = (int(seed) % 360) * np.pi / 180.0
        gain = 1.0 - DEPTH * (0.5 + 0.5 * np.sin(2 * np.pi * signature.parameters["tremolo_hz"] * t + phase))
        out = (vocal * gain).astype(np.float32)
        self._work_dir.mkdir(parents=True, exist_ok=True)
        path = self._work_dir / f"mock-{uuid.uuid4().hex}.wav"
        audio.write_wav(path, out)
        return Conversion(audio_path=str(path), provider="mock", origin="mock", seconds=len(out) / audio.SR,
                          cache_key=signature.key(vocal_path, seed), credits_estimated=0, credits_charged=0,
                          model=MODEL, voice_id=None, seed=int(seed))
