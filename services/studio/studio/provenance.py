"""Where a performance's voice really came from, in one object the Stage can show as a label.

``Performance.origin`` (contract section 2) already says live, cached, local or mock. The
provenance adds what is needed to check a claim of "ElevenLabs" afterwards: the model, the voice,
the mode, when the conversion was made, and ElevenLabs' own ``request-id`` and ``character-cost``
response headers. It is written into ``performance.json`` (and so into ``StudioJob.performance``)
as the field ``provenance``; readers that do not know it ignore it, as the contract's readers do
with any unknown field.

    "provenance": {
      "schema": "anyspeed.provenance/1",
      "label": "elevenlabs-live" | "elevenlabs-cached" | "local-dsp" | "mock",
      "provider": "elevenlabs" | "local-dsp" | "mock",
      "origin": "live" | "cached" | "local" | "mock",
      "model": str | null, "voice_id": str | null, "mode": str | null, "seed": int | null,
      "generated_at": ISO 8601 UTC | null,       # when the voice conversion itself was made
      "request_id": str | null,                  # ElevenLabs' request-id header
      "character_cost": int | null,              # ElevenLabs' character-cost header (credits)
      "credits_charged": int | null,             # balance after minus balance before, as measured (for a cached
                                                 # result: what the original conversion cost; this one cost 0)
      "cache_key": str,
      "simulated": bool                          # true: a test server on this machine, never ElevenLabs
    }

``label`` is the one field a page needs. A result from the localhost test server is ``mock`` with
``simulated: true``: it is never labelled as ElevenLabs.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Mapping

from anyspeed_contracts import Conversion, Performance

SCHEMA = "anyspeed.provenance/1"
LABELS = ("elevenlabs-live", "elevenlabs-cached", "local-dsp", "mock")
_BY_ORIGIN = {"live": "elevenlabs-live", "cached": "elevenlabs-cached", "local": "local-dsp", "mock": "mock"}


def label_for(origin: str, provider: str) -> str:
    """The label for a conversion. Only ElevenLabs results may carry an ``elevenlabs-*`` label."""
    if provider == "mock" or origin == "mock":
        return "mock"
    if provider != "elevenlabs":
        return "local-dsp"
    return _BY_ORIGIN.get(origin, "mock")


def _int_or_none(value: Any) -> int | None:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _str_or_none(value: Any) -> str | None:
    return str(value) if isinstance(value, str) and value else None


def build(conversion: Conversion, *, mode: str | None = None, meta: Mapping[str, Any] | None = None) -> dict:
    """The provenance of ``conversion``. ``meta`` is what the cache stored with it (receipt included)."""
    meta = dict(meta or {})
    simulated = bool(meta.get("simulated", False))
    return {
        "schema": SCHEMA,
        "label": label_for(conversion.origin, conversion.provider),
        "provider": conversion.provider,
        "origin": conversion.origin,
        "model": conversion.model,
        "voice_id": conversion.voice_id,
        "mode": _str_or_none(meta.get("mode")) or mode,
        "seed": conversion.seed,
        "generated_at": _str_or_none(meta.get("generated_at")),
        "request_id": _str_or_none(meta.get("request_id")),
        "character_cost": _int_or_none(meta.get("character_cost")),
        "credits_charged": _int_or_none(meta.get("credits_charged")) if conversion.origin == "cached" else conversion.credits_charged,
        "cache_key": conversion.cache_key,
        "simulated": simulated,
    }


def check(value: Any) -> dict | None:
    """A provenance read from a file, if it is one; anything else is dropped rather than trusted."""
    if not isinstance(value, dict) or value.get("schema") != SCHEMA or value.get("label") not in LABELS:
        return None
    if value["label"].startswith("elevenlabs-") and (value.get("provider") != "elevenlabs" or value.get("simulated")):
        return None
    return dict(value)


@dataclass(frozen=True)
class StudioPerformance(Performance):
    """A contract ``Performance`` with the Studio's ``provenance`` beside it. Everything else is unchanged."""

    provenance: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.provenance is not None and check(dict(self.provenance)) is None:
            raise ValueError("provenance does not match its schema")
        if self.provenance is not None and self.provenance.get("origin") not in (None, self.origin):
            raise ValueError("provenance and performance disagree about the origin")

    __hash__ = None  # type: ignore[assignment]  # holds a dict

    def to_dict(self) -> dict:
        out = super().to_dict()
        if self.provenance is not None:
            out["provenance"] = dict(self.provenance)
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "StudioPerformance":
        base = Performance.from_dict(data)
        values = {f.name: getattr(base, f.name) for f in fields(Performance)}
        provenance = check(data.get("provenance"))
        if provenance is not None and provenance.get("origin") != base.origin:
            provenance = None
        return cls(**values, provenance=provenance)


__all__ = ["SCHEMA", "LABELS", "StudioPerformance", "build", "check", "label_for"]
