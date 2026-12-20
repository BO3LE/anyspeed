"""Design a persona's ElevenLabs voice through the API, with an estimate first and nothing spent unasked.

    python -m studio.voice_design design --persona rashed            dry run: the plan, its cost, the balance
    python -m studio.voice_design design --persona rashed --yes      spend: one generation, three previews saved
    python -m studio.voice_design save --persona rashed --preview 2  dry run: which preview, which slot
    python -m studio.voice_design save --persona rashed --preview 2 --yes
                                                                     save it as a voice and write its id into
                                                                     personas/<id>/voice.json

The voice description and the preview text come from ``personas/<id>/voice.json``
(``providers.elevenlabs.voice_design``). They describe an original, fictional voice: its timbre,
never a real singer.

What the documentation says (docs/ELEVENLABS_RUNBOOK.md, "Sources"):

- ``POST /v1/text-to-voice/design`` returns three previews and is charged once, by the characters
  of the preview text (100 to 1,000 characters); our texts have 100, so one generation is about
  100 credits;
- ``POST /v1/text-to-voice`` saves one preview as a voice. It costs no credits but takes one of
  the Free plan's three custom voice slots.

Safety, the same as for conversions: without ``--yes`` (or typing ``yes`` at the prompt in a
terminal) nothing is sent but free GET requests; the account must be a plain Free account; the
call is written to the credit ledger before it is sent and is never retried; the balance is read
before and after, so the true cost is recorded. The key is read from ``services/studio/.env`` only
and is never printed.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, TextIO

from .config import Settings, is_elevenlabs_url, is_loopback_url
from .ledger import BudgetExceeded, Ledger
from .personas import PersonaStore, design_check
from .providers.base import LiveDisabled, ProviderError
from .providers.elevenlabs import (FREE_OUTPUT_FORMAT, REAL_ACCOUNT, SIMULATED_ACCOUNT, ElevenLabsClient, Subscription,
                                   classify_error, receipt_of)

REAL_SERVICE = "https://api.elevenlabs.io"
DEFAULT_DESIGN_MODEL = "eleven_multilingual_ttv_v2"       # the documented default of the design endpoint
DESIGN_MODELS = ("eleven_multilingual_ttv_v2", "eleven_ttv_v3", "eleven_ttv_v4")
_STAMP = re.compile(r"^\d{8}T\d{6}Z$")


class Stop(Exception):
    """The script stops here; ``code`` is the exit status. Nothing (more) was sent."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def _client(settings: Settings) -> tuple[ElevenLabsClient, bool]:
    if not settings.elevenlabs_api_key:
        raise Stop("No key yet: paste it after ELEVENLABS_API_KEY= in services/studio/.env and save the file.", 2)
    base = settings.elevenlabs_base_url or REAL_SERVICE
    if not (is_elevenlabs_url(base) or is_loopback_url(base)):
        raise Stop(f"STUDIO_ELEVENLABS_BASE_URL is {base!r}, which is not ElevenLabs. Nothing was sent.", 2)
    # live=True only lets this script's own requests reach ElevenLabs; each paid one is confirmed first.
    return ElevenLabsClient(base, settings.elevenlabs_api_key, live=True, timeout_s=settings.elevenlabs_timeout_s), is_loopback_url(base)


def _confirm(yes: bool, question: str, out: Callable[[str], Any], ask: Callable[[str], str] | None) -> bool:
    """True only for ``--yes`` or a typed ``yes``. Without a terminal there is no prompt: a dry run."""
    if yes:
        return True
    if ask is None:
        return False
    try:
        answer = ask(f"{question} Type yes to go ahead, anything else to stop: ")
    except EOFError:
        return False
    return answer.strip().lower() == "yes"


def _subscription(client: ElevenLabsClient) -> Subscription:
    try:
        return client.subscription()
    except (ProviderError, LiveDisabled) as exc:
        raise Stop(f"The account could not be read, so nothing was sent: {exc}") from None


def _persona_design(settings: Settings, persona_id: str) -> tuple[dict, dict, Path]:
    store = PersonaStore(settings.personas_dir)
    try:
        entry = store.get(persona_id)
    except Exception as exc:                                   # noqa: BLE001 - unknown persona or broken folder
        raise Stop(f"No persona {persona_id!r}: {exc}", 2) from None
    eleven = store.voice_entry(entry.persona.id, "elevenlabs")
    if eleven is None:
        raise Stop(f"personas/{persona_id}/voice.json has no usable elevenlabs entry.", 2)
    return dict(eleven), dict(eleven.get("voice_design") or {}), entry.folder / "voice.json"


def _designs_dir(settings: Settings, persona_id: str) -> Path:
    return settings.data_dir / "voice-design" / persona_id


def _ledger(settings: Settings) -> Ledger:
    return Ledger(settings.ledger_path, month_cap=settings.month_cap, live_reserve=settings.live_reserve,
                  presentation=settings.presentation)


# ---------------------------------------------------------------- design

def design(settings: Settings, persona_id: str, *, model: str, seed: int | None, yes: bool, again: bool,
           out: Callable[[str], Any], ask: Callable[[str], str] | None) -> int:
    eleven, brief, _ = _persona_design(settings, persona_id)
    cost, problems = design_check(brief)
    if problems:
        raise Stop(f"The voice-design brief of {persona_id} is not ready: {'; '.join(problems)}.", 2)
    if eleven.get("voice_id") and not again:
        raise Stop(f"{persona_id} already has a voice ({eleven['voice_id']}). Designing again spends credits; add --again if that is wanted.", 2)
    prompt, text = str(brief["prompt"]).strip(), str(brief["preview_text"])

    out(f"VOICE DESIGN for {persona_id}  (an original, fictional voice: timbre only, no real singer)\n")
    out(f"  endpoint      POST /v1/text-to-voice/design   model {model}   output {FREE_OUTPUT_FORMAT}\n")
    out(f"  description   {len(prompt)} characters: {prompt}\n")
    out(f"  preview text  {len(text)} characters\n")
    out(f"  estimate      {cost} credits for one generation of three previews (charged by the preview text's characters)\n")

    if not settings.elevenlabs_api_key:
        out("  balance       unknown: there is no key in services/studio/.env yet\n")
        out("\nDry run: nothing was sent.\n")
        return 0 if not yes else 2
    client, simulated = _client(settings)
    before = _subscription(client)
    refusal = before.billing_refusal()
    out(f"  balance       plan {before.tier}, {before.remaining} of {before.character_limit} credits left"
        f"{'' if before.voice_limit is None else f', voice slots {before.voice_slots_used}/{before.voice_limit}'}\n")
    if simulated:
        out("  server        a local test server, not ElevenLabs\n")
    if refusal is not None:
        raise Stop(f"Not usable: {refusal}. Nothing was sent.")
    account = SIMULATED_ACCOUNT if simulated else REAL_ACCOUNT
    ledger = _ledger(settings)
    budget = ledger.refusal(account, cost, used=before.character_count, limit=before.character_limit)
    if budget is not None:
        raise Stop(f"The credit ledger refuses it: {budget}. Nothing was sent.")
    if not _confirm(yes, f"Spend about {cost} credits on one voice design for {persona_id}?", out, ask):
        out("\nDry run: nothing was spent. Run again with --yes to spend it.\n")
        return 0

    body: dict[str, Any] = {"voice_description": prompt, "text": text, "model_id": model, "auto_generate_text": False}
    if seed is not None:
        body["seed"] = int(seed)
    try:
        call_id = ledger.reserve(account, estimate=cost, used=before.character_count, limit=before.character_limit,
                                 purpose="voice-design", persona_id=persona_id, period_end_unix=before.next_reset_unix)
    except BudgetExceeded as exc:
        raise Stop(f"The credit ledger refuses it: {exc}. Nothing was sent.") from None
    failure: str | None = None
    data: Any = None
    receipt: dict = {"request_id": None, "character_cost": None}
    try:
        try:
            response = client.request("POST", "/v1/text-to-voice/design", params={"output_format": FREE_OUTPUT_FORMAT}, json=body)
            receipt = receipt_of(response)
            if response.status_code != 200:
                raise classify_error(response.status_code, response.text)
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("previews"), list) or not data["previews"]:
                raise ProviderError("rejected", "the design answer has no previews")
        except (ProviderError, LiveDisabled) as exc:
            failure = str(exc)
        except ValueError:
            failure = "the design answer was not JSON"
    finally:
        try:
            after: Subscription | None = client.subscription()       # a failed call may still have been charged
        except (ProviderError, LiveDisabled):
            after = None
        charged = after.character_count - before.character_count if after is not None and after.character_count >= before.character_count else None
        ledger.close_call(call_id, status="failed" if failure else "ok", credits_charged=charged,
                          balance_after=after.character_count if after is not None else None, error=failure)
    if failure is not None:
        raise Stop(f"The voice design failed: {failure}. Charged: {charged if charged is not None else 'unknown'} credits.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    folder = _designs_dir(settings, persona_id) / stamp
    folder.mkdir(parents=True, exist_ok=True)
    previews = []
    for number, preview in enumerate(data["previews"], 1):
        if not isinstance(preview, dict) or not isinstance(preview.get("generated_voice_id"), str):
            continue
        name = None
        try:
            audio_bytes = base64.b64decode(str(preview.get("audio_base_64") or ""), validate=True)
            if audio_bytes:
                name = f"preview-{number}.mp3"
                (folder / name).write_bytes(audio_bytes)
        except (binascii.Error, ValueError):
            name = None
        previews.append({"number": number, "generated_voice_id": preview["generated_voice_id"], "file": name,
                         "duration_secs": preview.get("duration_secs"), "language": preview.get("language")})
    record = {
        "schema": "anyspeed.voice-design/1", "persona_id": persona_id, "provider": "mock" if simulated else "elevenlabs",
        "simulated": simulated, "model": model, "voice_description": prompt, "text": data.get("text") or text, "seed": body.get("seed"),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "credits_estimated": cost, "credits_charged": charged,
        "request_id": receipt.get("request_id"), "character_cost": receipt.get("character_cost"), "previews": previews,
        "saved_voice_id": None,
    }
    (folder / "design.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out(f"\nDone. Charged {charged if charged is not None else 'unknown'} credits"
        f" (character-cost header: {receipt.get('character_cost')}, request-id: {receipt.get('request_id')}).\n")
    out(f"Previews in {folder}:\n")
    for p in previews:
        out(f"  {p['number']}  {p['file'] or '(no audio)'}\n")
    out(f"Listen to them, then: python -m studio.voice_design save --persona {persona_id} --preview N   (dry run first; add --yes to save)\n")
    return 0


# ---------------------------------------------------------------- save

def _latest_design(settings: Settings, persona_id: str, stamp: str | None) -> tuple[Path, dict]:
    root = _designs_dir(settings, persona_id)
    if stamp is not None:
        if not _STAMP.match(stamp):
            raise Stop("--design is a folder name such as 20261220T120000Z.", 2)
        folders = [root / stamp]
    else:
        folders = sorted((p for p in root.iterdir() if p.is_dir() and _STAMP.match(p.name)), reverse=True) if root.is_dir() else []
    for folder in folders:
        try:
            return folder, json.loads((folder / "design.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    raise Stop(f"No voice design for {persona_id} yet: run python -m studio.voice_design design --persona {persona_id} first.", 2)


def write_voice_id(voice_json: Path, voice_id: str, *, status: str, extra: dict) -> None:
    """Put the voice id into ``voice.json`` and note where it came from. The rest of the file is kept as it is."""
    data = json.loads(voice_json.read_text(encoding="utf-8"))
    eleven = data["providers"]["elevenlabs"]
    eleven["voice_id"] = voice_id
    design_block = eleven.setdefault("voice_design", {})
    design_block["status"] = status
    design_block.update(extra)
    temporary = voice_json.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(voice_json)


def save(settings: Settings, persona_id: str, *, preview: int, stamp: str | None, name: str | None, yes: bool,
         out: Callable[[str], Any], ask: Callable[[str], str] | None) -> int:
    eleven, brief, voice_json = _persona_design(settings, persona_id)
    folder, record = _latest_design(settings, persona_id, stamp)
    chosen = next((p for p in record.get("previews", []) if p.get("number") == preview), None)
    if chosen is None:
        raise Stop(f"The design in {folder} has no preview {preview}.", 2)
    if record.get("saved_voice_id"):
        raise Stop(f"A preview of this design was already saved as {record['saved_voice_id']}.", 2)
    voice_name = name or f"AnySpeed {persona_id.capitalize()} (original persona)"
    others = [p["generated_voice_id"] for p in record.get("previews", []) if p is not chosen and p.get("generated_voice_id")]
    out(f"SAVE VOICE for {persona_id}: preview {preview} of {folder.name} as {voice_name!r}\n")
    out("  endpoint      POST /v1/text-to-voice\n")
    out("  estimate      0 credits; it takes one custom voice slot (the Free plan has 3)\n")
    client, simulated = _client(settings)
    if bool(record.get("simulated")) != simulated:
        raise Stop("This design was made on another server than the one configured now. Nothing was sent.", 2)
    sub = _subscription(client)
    refusal = sub.billing_refusal()
    out(f"  balance       plan {sub.tier}, {sub.remaining} credits left"
        f"{'' if sub.voice_limit is None else f', voice slots {sub.voice_slots_used}/{sub.voice_limit}'}\n")
    if refusal is not None:
        raise Stop(f"Not usable: {refusal}. Nothing was sent.")
    if sub.voice_limit is not None and sub.voice_slots_used is not None and sub.voice_slots_used >= sub.voice_limit:
        raise Stop("Every custom voice slot is in use. Free one on the ElevenLabs website first. Nothing was sent.")
    if not _confirm(yes, f"Save preview {preview} as a voice for {persona_id} (uses a voice slot)?", out, ask):
        out("\nDry run: nothing was saved. Run again with --yes to save it.\n")
        return 0
    body = {"voice_name": voice_name, "voice_description": str(record.get("voice_description") or brief.get("prompt") or ""),
            "generated_voice_id": chosen["generated_voice_id"], "played_not_selected_voice_ids": others or None,
            "labels": {"project": "anyspeed", "persona": persona_id, "fictional": "true"}}
    try:
        response = client.request("POST", "/v1/text-to-voice", json=body)
    except (ProviderError, LiveDisabled) as exc:
        raise Stop(f"The voice could not be saved: {exc}") from None
    if response.status_code != 200:
        raise Stop(f"The voice could not be saved: {classify_error(response.status_code, response.text)}")
    try:
        voice_id = response.json().get("voice_id")
    except (ValueError, AttributeError):
        voice_id = None
    if not isinstance(voice_id, str) or not voice_id.strip():
        raise Stop("ElevenLabs answered without a voice id; check My Voices on the website.")
    _ledger(settings).event("voice_saved", persona_id=persona_id, voice_id=voice_id, simulated=simulated,
                            generated_voice_id=chosen["generated_voice_id"])
    record["saved_voice_id"] = voice_id
    record["saved_preview"] = preview
    (folder / "design.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    write_voice_id(voice_json, voice_id, status=f"designed {today} through the API (preview {preview} of {folder.name})",
                   extra={"design_model": record.get("model"), "design_request_id": record.get("request_id")})
    out(f"\nSaved as {voice_id}. Written into {voice_json}.\n")
    if simulated:
        out("Note: this came from a local test server; the id opens nothing on ElevenLabs.\n")
    out(f"Next: python -m studio.trial --persona {persona_id}   (dry run first)\n")
    return 0


# ---------------------------------------------------------------- command line

def main(argv: list[str] | None = None, settings: Settings | None = None, *, stdout: TextIO | None = None,
         ask: Callable[[str], str] | None | bool = True) -> int:
    parser = argparse.ArgumentParser(prog="python -m studio.voice_design", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    d = commands.add_parser("design", help="generate three previews (costs credits; dry run without --yes)")
    d.add_argument("--persona", default="rashed")
    d.add_argument("--model", default=DEFAULT_DESIGN_MODEL, choices=DESIGN_MODELS)
    d.add_argument("--seed", type=int, default=None)
    d.add_argument("--again", action="store_true", help="design even though the persona already has a voice id")
    d.add_argument("--yes", action="store_true", help="spend the credits without asking")
    s = commands.add_parser("save", help="save one preview as a voice and write its id into voice.json (no credits; one slot)")
    s.add_argument("--persona", default="rashed")
    s.add_argument("--preview", type=int, required=True, help="1, 2 or 3")
    s.add_argument("--design", default=None, help="the design folder (default: the latest)")
    s.add_argument("--name", default=None, help="the voice's name in the account")
    s.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    settings = settings if settings is not None else Settings.load()
    stream = stdout or sys.stdout
    out = stream.write
    if ask is True:
        ask = input if sys.stdin is not None and sys.stdin.isatty() else None
    try:
        if args.command == "design":
            return design(settings, args.persona, model=args.model, seed=args.seed, yes=args.yes, again=args.again, out=out, ask=ask or None)
        return save(settings, args.persona, preview=args.preview, stamp=args.design, name=args.name, yes=args.yes, out=out, ask=ask or None)
    except Stop as stop:
        out(f"{stop}\n")
        return stop.code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
