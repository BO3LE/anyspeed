"""A read-only look at the ElevenLabs account behind the key in ``services/studio/.env``.

    python -m studio.account

It sends GET requests and nothing else: the subscription (plan and credit balance) and the
list of voices saved in the account (in pages, if there are many). No audio is sent and no credit is used. The key is read from
the ``.env`` file by the Studio's own settings and is never printed.

It answers the three questions that decide whether a live conversion can work:

1. Does the key work, and may it read the account (the Studio must see a Free plan before it spends)?
2. How many credits are left?
3. Which voices can the personas be given, and which persona already has one?
"""
from __future__ import annotations

import sys
from typing import Any

from .config import Settings, is_elevenlabs_url, is_loopback_url
from .personas import PersonaStore
from .providers.base import LiveDisabled, ProviderError
from .providers.elevenlabs import ElevenLabsClient, classify_error

REAL_SERVICE = "https://api.elevenlabs.io"


def _voices(client: ElevenLabsClient) -> list[dict[str, Any]]:
    """The voices saved in the account. GET requests; they cost nothing.

    ``/v2/voices`` is the current list (in pages); ``/v1/voices`` is the older one, tried only when
    the server does not know the new path.
    """
    voices: list[dict[str, Any]] = []
    token: str | None = None
    for _ in range(10):                                   # at most 1,000 voices; a Free account has a handful
        params: dict[str, Any] = {"page_size": 100}
        if token:
            params["next_page_token"] = token
        response = client._send("GET", "/v2/voices", params=params)  # noqa: SLF001 - no public call for this read
        if response.status_code in (404, 405) and not voices:
            response = client._send("GET", "/v1/voices")  # noqa: SLF001
            token = None
        if response.status_code != 200:
            raise classify_error(response.status_code, response.text)
        data = response.json()
        page = data.get("voices") if isinstance(data, dict) else None
        voices.extend(v for v in page if isinstance(v, dict)) if isinstance(page, list) else None
        token = data.get("next_page_token") if isinstance(data, dict) and data.get("has_more") else None
        if not token:
            break
    return voices


def _describe(voice: dict[str, Any]) -> str:
    labels = voice.get("labels") if isinstance(voice.get("labels"), dict) else {}
    words = [str(labels[k]) for k in ("gender", "age", "accent", "descriptive", "description", "use_case") if labels.get(k)]
    return ", ".join(words)


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    del argv
    settings = settings if settings is not None else Settings.load()
    out = sys.stdout.write
    if not settings.elevenlabs_api_key:
        out("No key yet: paste it after ELEVENLABS_API_KEY= in services/studio/.env and save the file.\n")
        return 2
    base = settings.elevenlabs_base_url or REAL_SERVICE
    if not (is_elevenlabs_url(base) or is_loopback_url(base)):     # loopback: the tests' stand-in server
        out(f"STUDIO_ELEVENLABS_BASE_URL is {base!r}, which is not ElevenLabs. Nothing was sent.\n")
        return 2
    # live=True here only lets the two GET requests below reach ElevenLabs; this module converts nothing.
    client = ElevenLabsClient(base, settings.elevenlabs_api_key, live=True, timeout_s=30.0)
    out("Read-only check: GET requests only, no audio, no credits.\n\n")

    status = 0
    try:
        sub = client.subscription()
    except (ProviderError, LiveDisabled) as exc:
        out(f"ACCOUNT   could not be read: {exc}\n")
        out("          If the key works for other calls, it lacks the permission to read the account (User: Read).\n")
        out("          Without it the Studio cannot confirm the Free plan and will not spend a credit.\n")
        status = 1
    else:
        refusal = sub.billing_refusal()
        out(f"ACCOUNT   plan: {sub.tier}   credits used: {sub.character_count} of {sub.character_limit}   left: {sub.remaining}\n")
        out(f"          {'Not usable for live conversion: ' + refusal if refusal else 'Free plan with no paid billing: the Studio may use it.'}\n")
        if refusal:
            status = 1

    try:
        voices = _voices(client)
    except (ProviderError, LiveDisabled) as exc:
        out(f"\nVOICES    could not be listed: {exc}\n")
        out("          The key probably lacks the permission to read voices (Voices: Read). The voice ids can\n")
        out("          also be copied by hand from the ElevenLabs website (My Voices, More actions, Copy voice ID).\n")
        voices = None
    else:
        out(f"\nVOICES    {len(voices)} in the account\n")
        for voice in voices:
            out(f"          {str(voice.get('voice_id')):24} {str(voice.get('name'))[:34]:34} {str(voice.get('category') or '')[:12]:12} {_describe(voice)}\n")

    known = {str(v.get("voice_id")) for v in voices} if voices is not None else None
    out("\nPERSONAS\n")
    store = PersonaStore(settings.personas_dir)
    for entry in store.list():
        voice = store.voice_entry(entry.persona.id, "elevenlabs") or {}
        voice_id = voice.get("voice_id")
        if not voice_id:
            note = "no voice id yet"
        elif known is None:
            note = f"{voice_id} (not checked against the account)"
        else:
            note = f"{voice_id} ({'in the account' if voice_id in known else 'NOT in the account'})"
        out(f"          {entry.persona.id:8} {note}\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
