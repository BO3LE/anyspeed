"""Voice providers behind the contract's ``VoiceProvider`` protocol."""
from __future__ import annotations

from pathlib import Path

from ..config import Settings
from ..ledger import Ledger
from ..personas import PersonaStore
from .base import LiveDisabled, ProviderError, UnavailableProvider, VoiceSignature
from .elevenlabs import ElevenLabsClient, ElevenLabsProvider
from .local_dsp import LocalDspProvider
from .mock import MockProvider

SEED_VC_REASON = ("not installed: Seed-VC is GPL-3.0 and is kept outside this repository as a separate tool; "
                  "only its place behind the provider interface exists")

__all__ = ["build_providers", "ElevenLabsClient", "ElevenLabsProvider", "LocalDspProvider", "MockProvider",
           "UnavailableProvider", "ProviderError", "LiveDisabled", "VoiceSignature"]


def build_providers(settings: Settings, personas: PersonaStore, ledger: Ledger, work_dir: Path | None = None) -> dict:
    """One provider per name in the contract's ``PROVIDERS``, built from the settings alone."""
    work = Path(work_dir) if work_dir is not None else settings.work_dir
    client = ElevenLabsClient(settings.elevenlabs_base_url, settings.elevenlabs_api_key, live=settings.live,
                              timeout_s=settings.elevenlabs_timeout_s)
    return {
        "elevenlabs": ElevenLabsProvider(client=client, personas=personas, ledger=ledger, work_dir=work, live=settings.live,
                                         credits_per_minute=settings.credits_per_minute, has_key=bool(settings.elevenlabs_api_key)),
        "local-dsp": LocalDspProvider(personas, work),
        "seed-vc": UnavailableProvider("seed-vc", SEED_VC_REASON),
        "mock": MockProvider(personas, work),
    }
