"""The voice stage: which provider converts a vocal, under the credit-safety rules.

Contract, section 6. In short:

- an identical request is served from the cache and never reaches a provider again;
- ElevenLabs is called only when live mode is on **and** the request says ``allow_live``;
- ``provider: "auto"`` (the default) tries ElevenLabs and falls through to the local provider on
  any refusal or failure, so a performance is always produced and always labelled honestly;
- naming a provider is strict: if it cannot be used, the request fails with the contract's error
  code instead of quietly becoming something else.
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from anyspeed_contracts import PROVIDERS, Conversion, Persona

from . import audio, provenance
from .cache import CacheEntry, ConversionCache
from .errors import StudioError
from .ledger import BudgetExceeded, Ledger
from .providers.base import COPYRIGHT, QUOTA, LiveDisabled, ProviderError

log = logging.getLogger("studio.voice")

AUTO = "auto"
FALLBACK = "local-dsp"


@dataclass(frozen=True)
class Refusal:
    """Why a provider was not used. ``code`` is one of the contract's error codes."""

    provider: str
    code: str
    message: str


@dataclass(frozen=True)
class VoiceOutcome:
    conversion: Conversion
    fallback: Refusal | None = None            # set when "auto" fell through from ElevenLabs
    provenance: dict | None = None             # studio.provenance: what the page shows as the voice's label


@dataclass(frozen=True)
class Plan:
    """What a request would do, worked out without converting anything (``POST /v1/estimate``)."""

    provider: str
    credits: int
    cached: bool
    allowed: bool
    reason: str | None


def _refusal_from(provider: str, exc: Exception) -> Refusal:
    if isinstance(exc, LiveDisabled):
        return Refusal(provider, "live_disabled", str(exc))
    if isinstance(exc, BudgetExceeded):
        return Refusal(provider, "budget_exceeded", f"The credit ledger refused the conversion: {exc}.")
    if isinstance(exc, ProviderError):
        if exc.kind == COPYRIGHT:
            return Refusal(provider, "copyrighted_material", exc.message)
        if exc.kind == QUOTA:
            return Refusal(provider, "budget_exceeded", exc.message)
        return Refusal(provider, "provider_unavailable", exc.message)
    raise exc


class VoiceService:
    def __init__(self, providers: dict, cache: ConversionCache, ledger: Ledger):
        missing = [name for name in PROVIDERS if name not in providers]
        if missing:
            raise ValueError(f"no provider object for {missing}")
        self.providers = providers
        self.cache = cache
        self.ledger = ledger
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ helpers

    def _label(self, provider, conversion: Conversion) -> Conversion:
        """A conversion made by a test server on this machine is development data: label it ``mock``."""
        if conversion.provider == "elevenlabs" and getattr(provider, "simulated", False):
            return replace(conversion, provider="mock", origin="mock")
        return conversion

    def _outcome(self, provider, persona: Persona, conversion: Conversion, fallback: Refusal | None = None) -> VoiceOutcome:
        """The conversion with its provenance, read from the cache entry it now lives in."""
        entry = self.cache.get(conversion.cache_key)
        signature = provider.signature(persona) if conversion.provider == provider.name else None
        meta = dict(entry.meta) if entry is not None else {}
        return VoiceOutcome(conversion, fallback,
                            provenance.build(conversion, mode=signature.mode if signature is not None else None, meta=meta))

    def _from_cache(self, provider, entry: CacheEntry) -> Conversion:
        meta = entry.meta
        name = meta.get("provider", provider.name)
        origin = {"elevenlabs": "cached", "local-dsp": "local", "mock": "mock"}.get(name, "local")
        conversion = Conversion(audio_path=str(entry.audio_path), provider=name, origin=origin,
                                seconds=float(meta.get("seconds", 0.0)), cache_key=entry.key, credits_estimated=0,
                                credits_charged=0, model=meta.get("model"), voice_id=meta.get("voice_id"), seed=meta.get("seed"))
        if conversion.provider == "elevenlabs" and meta.get("simulated"):
            return replace(conversion, provider="mock", origin="mock")
        return self._label(provider, conversion)

    def _store(self, provider, conversion: Conversion, persona: Persona) -> Conversion:
        """Move a fresh conversion into the cache and point the result at the cached file."""
        produced = Path(conversion.audio_path)
        take_receipt = getattr(provider, "receipt", None)
        receipt = (take_receipt(conversion.cache_key) if callable(take_receipt) else None) or {}
        signature = provider.signature(persona)
        entry = self.cache.put(conversion.cache_key, produced, {
            "provider": conversion.provider, "model": conversion.model, "voice_id": conversion.voice_id, "seed": conversion.seed,
            "seconds": conversion.seconds, "persona_id": persona.id, "credits_estimated": conversion.credits_estimated,
            "credits_charged": conversion.credits_charged, "simulated": bool(getattr(provider, "simulated", False)),
            # provenance (studio/provenance.py): ElevenLabs' request-id and character-cost headers, the mode, the time
            "mode": receipt.get("mode") or (signature.mode if signature is not None else None),
            "generated_at": receipt.get("generated_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "request_id": receipt.get("request_id"), "character_cost": receipt.get("character_cost"),
        })
        try:
            os.remove(produced)
        except OSError:
            pass
        return self._label(provider, replace(conversion, audio_path=str(entry.audio_path)))

    def _lookup(self, provider, persona: Persona, vocal_path: str | None, seed: int) -> CacheEntry | None:
        if vocal_path is None:
            return None
        signature = provider.signature(persona)
        if signature is None:
            return None
        return self.cache.get(signature.key(vocal_path, seed))

    def _elevenlabs_refusal(self, provider, persona: Persona, *, allow_live: bool, seconds: float, read_account: bool) -> Refusal | None:
        """Why ElevenLabs may not be called for this request, or None. Sends nothing that costs credits."""
        if not getattr(provider, "live", False):
            return Refusal("elevenlabs", "live_disabled", "Live conversion is switched off for this run (STUDIO_ELEVENLABS_LIVE is not 1).")
        if not allow_live:
            return Refusal("elevenlabs", "live_disabled", "The request did not set allow_live, so no credits may be spent on it.")
        reason = provider.unavailable_reason()
        if reason is not None:
            return Refusal("elevenlabs", "provider_unavailable", f"ElevenLabs cannot be used: {reason}.")
        ready, why = provider.readiness(persona)
        if not ready:
            return Refusal("elevenlabs", "provider_unavailable", f"ElevenLabs cannot be used for {persona.name}: {why}.")
        if read_account:
            try:
                subscription = provider.subscription(max_age_s=15.0)
            except (ProviderError, LiveDisabled) as exc:
                return _refusal_from("elevenlabs", exc)
            billing = subscription.billing_refusal()
            if billing is not None:
                return Refusal("elevenlabs", "provider_unavailable", f"Live conversion refused: {billing}.")
            budget = provider.budget_refusal(provider.estimate_credits(seconds), subscription)
            if budget is not None:
                return Refusal("elevenlabs", "budget_exceeded", f"The credit ledger would refuse the conversion: {budget}.")
        return None

    def _require(self, name: str):
        if name not in self.providers:
            raise StudioError("bad_request", f"provider must be one of {', '.join(PROVIDERS)} or 'auto'.")
        return self.providers[name]

    def early_refusal(self, persona: Persona, *, provider: str, allow_live: bool) -> Refusal | None:
        """A refusal that is already certain before any audio is read, for a request that names ElevenLabs.

        Only when the persona has no voice id: then nothing can be in the cache for it either.
        """
        if provider != "elevenlabs":
            return None
        eleven = self.providers["elevenlabs"]
        if eleven.signature(persona) is not None:
            return None
        return self._elevenlabs_refusal(eleven, persona, allow_live=allow_live, seconds=0.0, read_account=False)

    # ------------------------------------------------------------------ planning

    def plan(self, persona: Persona, *, provider: str = AUTO, seconds: float, vocal_path: str | None = None, seed: int = 0,
             allow_live: bool = True) -> Plan:
        """What ``convert`` would do. Reads the account's balance when live mode is on; converts nothing."""
        if provider == AUTO or provider == "elevenlabs":
            eleven = self.providers["elevenlabs"]
            label = "mock" if getattr(eleven, "simulated", False) else "elevenlabs"
            if self._lookup(eleven, persona, vocal_path, seed) is not None:
                return Plan(label, 0, True, True, None)
            refusal = self._elevenlabs_refusal(eleven, persona, allow_live=allow_live, seconds=seconds, read_account=True)
            if refusal is None:
                return Plan(label, eleven.estimate_credits(seconds), False, True, None)
            if provider == "elevenlabs":
                return Plan(label, eleven.estimate_credits(seconds), False, False, refusal.message)
            local = self.plan(persona, provider=FALLBACK, seconds=seconds, vocal_path=vocal_path, seed=seed, allow_live=allow_live)
            note = f"ElevenLabs would not be used ({refusal.code}): {refusal.message} The local timbre change would be used instead."
            return replace(local, reason=note if local.allowed else local.reason)
        chosen = self._require(provider)
        ready, why = chosen.readiness(persona) if chosen.available() else (False, chosen.unavailable_reason())
        if not ready:
            return Plan(provider, 0, False, False, why)
        return Plan(provider, 0, self._lookup(chosen, persona, vocal_path, seed) is not None, True, None)

    # ------------------------------------------------------------------ converting

    def convert(self, vocal_path: str, persona: Persona, *, seed: int = 0, provider: str = AUTO, allow_live: bool = False) -> VoiceOutcome:
        with self._lock:
            eleven = self.providers["elevenlabs"]
            if provider == AUTO:
                try:
                    return self._outcome(eleven, persona, self._convert_elevenlabs(vocal_path, persona, seed=seed, allow_live=allow_live))
                except _Refused as refused:
                    refusal = refused.refusal
                    log.info("falling through to %s: %s (%s)", FALLBACK, refusal.code, refusal.message)
                    self.ledger.event("fall_through", persona_id=persona.id, code=refusal.code, message=refusal.message, to=FALLBACK)
                    return self._outcome(self.providers[FALLBACK], persona,
                                         self._convert_local(FALLBACK, vocal_path, persona, seed=seed), fallback=refusal)
            if provider == "elevenlabs":
                try:
                    return self._outcome(eleven, persona, self._convert_elevenlabs(vocal_path, persona, seed=seed, allow_live=allow_live))
                except _Refused as refused:
                    self.ledger.event("refused", persona_id=persona.id, code=refused.refusal.code, message=refused.refusal.message)
                    raise StudioError(refused.refusal.code, refused.refusal.message) from None
            chosen = self._require(provider)
            return self._outcome(chosen, persona, self._convert_local(provider, vocal_path, persona, seed=seed))

    def _convert_elevenlabs(self, vocal_path: str, persona: Persona, *, seed: int, allow_live: bool) -> Conversion:
        provider = self.providers["elevenlabs"]
        entry = self._lookup(provider, persona, vocal_path, seed)
        if entry is not None:                                  # never regenerate: no call, whatever the switches say
            self.ledger.event("cache_hit", persona_id=persona.id, cache_key=entry.key)
            return self._from_cache(provider, entry)
        refusal = self._elevenlabs_refusal(provider, persona, allow_live=allow_live, seconds=audio.duration_of(vocal_path), read_account=False)
        if refusal is not None:
            raise _Refused(refusal)
        try:
            with provider.permit():
                conversion = provider.convert(vocal_path, persona, seed=seed)
        except (LiveDisabled, BudgetExceeded, ProviderError) as exc:
            raise _Refused(_refusal_from("elevenlabs", exc)) from None
        return self._store(provider, conversion, persona)

    def _convert_local(self, name: str, vocal_path: str, persona: Persona, *, seed: int) -> Conversion:
        provider = self.providers[name]
        if not provider.available():
            raise StudioError("provider_unavailable", f"The provider {name!r} cannot be used: {provider.unavailable_reason()}.")
        ready, why = provider.readiness(persona)
        if not ready:
            raise StudioError("provider_unavailable", f"The provider {name!r} cannot be used for {persona.name}: {why}.")
        entry = self._lookup(provider, persona, vocal_path, seed)
        if entry is not None:
            return self._from_cache(provider, entry)
        try:
            conversion = provider.convert(vocal_path, persona, seed=seed)
        except ProviderError as exc:
            raise StudioError("provider_unavailable", exc.message) from None
        return self._store(provider, conversion, persona)


class _Refused(Exception):
    def __init__(self, refusal: Refusal):
        super().__init__(refusal.message)
        self.refusal = refusal
