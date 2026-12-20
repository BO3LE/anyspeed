"""What the voice providers share.

The contract's ``VoiceProvider`` protocol (``name``, ``available``, ``estimate_credits``,
``convert``) is all the pipeline needs. The Studio's own providers add two things the cache and the
personas endpoint use: ``signature`` (what decides how a conversion sounds) and ``readiness``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from anyspeed_contracts import Persona

from ..audio import file_sha256
from ..cache import conversion_key

# Kinds of provider failure. The first three are the ones the contract names for the fall-through
# to the local provider; the other two are treated the same way.
QUOTA, COPYRIGHT, NETWORK, UNAVAILABLE, REJECTED = "quota", "copyright", "network", "unavailable", "rejected"


class ProviderError(Exception):
    """A provider could not convert. ``kind`` is one of quota, copyright, network, unavailable, rejected."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


class LiveDisabled(Exception):
    """A paid call was attempted while it is not allowed. Nothing was sent."""


@dataclass(frozen=True)
class VoiceSignature:
    """Everything, apart from the audio and the seed, that decides what a conversion sounds like."""

    provider: str
    model: str | None
    voice_id: str | None
    mode: str | None
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def key(self, vocal_path: str, seed: int) -> str:
        return conversion_key(audio_sha256=file_sha256(vocal_path), provider=self.provider, model=self.model,
                              voice_id=self.voice_id, mode=self.mode, seed=seed, parameters=self.parameters)


class UnavailableProvider:
    """A provider that is named in the contract but not installed here (``seed-vc``)."""

    def __init__(self, name: str, reason: str):
        self.name = name
        self._reason = reason

    def available(self) -> bool:
        return False

    def unavailable_reason(self) -> str | None:
        return self._reason

    def estimate_credits(self, seconds: float) -> int:
        return 0

    def readiness(self, persona: Persona) -> tuple[bool, str | None]:
        return False, self._reason

    def signature(self, persona: Persona) -> VoiceSignature | None:
        return None

    def convert(self, vocal_path: str, persona: Persona, *, seed: int):
        raise ProviderError(UNAVAILABLE, self._reason)
