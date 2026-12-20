"""The first real singing conversion: one 15-second excerpt, estimate first, nothing spent unasked.

    python -m studio.trial                          dry run: the excerpt, the estimate, the balance
    python -m studio.trial --yes                    convert it with ElevenLabs and make the performance
    python -m studio.trial --track 020086 --start 5 --persona rashed
    python -m studio.trial --upload-id ID           the team's own recording (handed over with POST /v1/uploads)

Without ``--track`` it picks a library song that the licence check allows to be changed and that
``singing.json`` measured as sung all through its best 15 seconds, preferring a public-domain
dedication (CC0) and then the largest share of voice.

It runs the Studio's own pipeline in this process, with live conversion switched on for this run
only, and through every gate a request from the Stage goes through: the persona must have a
voice id, the account must be a plain Free account, the ledger must allow the estimate, a song
must have been separated into a clean vocal (nothing is sent otherwise), the cache answers an
identical request without a call, and a paid call is never retried. Without ``--yes`` (or typing
``yes`` at the prompt) nothing is sent but the free balance read.

The result is a normal performance in ``var/performances/<id>/``, which the Studio serves and
``python -m studio.pack`` can pack. Its ``performance.json`` carries ``provenance``
(``studio/provenance.py``): ``label`` is ``elevenlabs-live`` for a fresh conversion and
``elevenlabs-cached`` when it came from the cache.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable, TextIO

from anyspeed_contracts import MAX_PREVIEW_SECONDS

from . import audio
from .config import Settings, is_elevenlabs_url, is_loopback_url
from .errors import StudioError
from .pipeline import PerformanceRequest, prepare_vocal, run_performance
from .providers import build_providers
from .providers.base import LiveDisabled, ProviderError

REAL_SERVICE = "https://api.elevenlabs.io"
DOCUMENTED_CREDITS_PER_MINUTE = 1000          # the pricing page's Voice Changer rate; the Studio plans with STUDIO_CREDITS_PER_MINUTE
MIN_SUNG = 0.9
MIN_SHARE = 0.5


def pick_track(tracks: list[dict]) -> dict | None:
    """The best listed track for a first test: sung all through, a clean vocal, the plainest licence."""
    good = [t for t in tracks if isinstance(t.get("singing"), dict)
            and t["singing"].get("sung", 0) >= MIN_SUNG and t["singing"].get("share", 0) >= MIN_SHARE]
    if not good:
        return None

    def rank(t: dict) -> tuple:
        licence = f"{t.get('license') or ''} {t.get('license_url') or ''}".lower()
        public = "cc0" in licence or "publicdomain" in licence or "public domain" in licence
        return (0 if public else 1, -float(t["singing"]["share"]), -float(t["singing"]["sung"]), t["id"])

    return sorted(good, key=rank)[0]


def _confirm(yes: bool, question: str, ask: Callable[[str], str] | None) -> bool:
    if yes:
        return True
    if ask is None:
        return False
    try:
        return ask(f"{question} Type yes to go ahead, anything else to stop: ").strip().lower() == "yes"
    except EOFError:
        return False


def main(argv: list[str] | None = None, settings: Settings | None = None, *, stdout: TextIO | None = None,
         ask: Callable[[str], str] | None | bool = True, provider_factory: Callable | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m studio.trial", description=__doc__.split("\n\n")[0])
    parser.add_argument("--persona", default="rashed")
    parser.add_argument("--track", default=None, help="a library track id (default: picked from singing.json)")
    parser.add_argument("--upload-id", default=None, help="a recording handed over with POST /v1/uploads, instead of a track")
    parser.add_argument("--start", type=float, default=None, help="start of the excerpt in seconds (default: the track's best part)")
    parser.add_argument("--seconds", type=float, default=MAX_PREVIEW_SECONDS)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--maqam", default=None, help="also retune to a maqam (free: it happens after the conversion)")
    parser.add_argument("--yes", action="store_true", help="spend the credits without asking")
    args = parser.parse_args(argv)
    out = (stdout or sys.stdout).write
    if ask is True:
        ask = input if sys.stdin is not None and sys.stdin.isatty() else None

    from .app import build_studio                     # imported here: building the app pulls in FastAPI

    settings = settings if settings is not None else Settings.load()
    if not 0 < args.seconds <= MAX_PREVIEW_SECONDS:
        out(f"--seconds is at most {MAX_PREVIEW_SECONDS:g}: the first conversion is a preview.\n")
        return 2
    has_key = bool(settings.elevenlabs_api_key)
    base = settings.elevenlabs_base_url or REAL_SERVICE
    if not (is_elevenlabs_url(base) or is_loopback_url(base)):
        out(f"STUDIO_ELEVENLABS_BASE_URL is {base!r}, which is not ElevenLabs. Nothing was sent.\n")
        return 2
    # Live for this process only; every request below still needs allow_live, a voice id, a Free plan and the ledger's yes.
    settings = dataclasses.replace(settings, live=has_key, elevenlabs_base_url=base)
    studio, personas, ledger = build_studio(settings, provider_factory or build_providers)
    eleven = studio.voice.providers["elevenlabs"]
    try:
        persona = personas.get(args.persona).persona
    except StudioError as exc:
        out(f"{exc.message}\n")
        return 2

    # ------------------------------------------------------------ the excerpt
    if args.upload_id:
        source: dict = {"kind": "recording", "upload_id": args.upload_id}
        start = args.start or 0.0
        described = f"recording {args.upload_id}"
    else:
        tracks, _ = studio.sources.library.listing()
        if args.track:
            track = next((t for t in tracks if t["id"] == args.track), None)
            if track is None:
                out(f"Track {args.track} is not one a persona may sing here (licence, or its audio is not in the library folder).\n")
                return 2
        else:
            track = pick_track(tracks)
            if track is None:
                out("No listed track is measured as sung throughout (singing.json); name one with --track.\n")
                return 2
        source = {"kind": "library", "track_id": track["id"]}
        start = args.start if args.start is not None else float((track.get("singing") or {}).get("start_s") or 0.0)
        described = (f"track {track['id']} \"{track['title']}\" by {track['artist'] or 'unknown'}; licence {track['license']}"
                     f"{' (' + track['license_url'] + ')' if track.get('license_url') else ''}")
        if track.get("singing"):
            described += f"; sung {track['singing']['sung']:.0%}, voice share {track['singing']['share']:.0%}"
    request = PerformanceRequest(persona=persona, source=source, maqam_id=args.maqam, start_s=start, duration_s=args.seconds,
                                 provider="elevenlabs", allow_live=True, seed=args.seed)

    out(f"SINGING CONVERSION for {persona.id}\n")
    out(f"  source        {described}\n")
    out(f"  excerpt       {start:g} s to {start + args.seconds:g} s\n")
    signature = eleven.signature(persona)
    if signature is None:
        out("  voice         none yet: run python -m studio.voice_design first\n")
    else:
        out(f"  voice         {signature.voice_id}, model {signature.model}, mode {signature.mode}\n")
    try:
        excerpt, stems, hold = prepare_vocal(studio, request, heavy=False)
    except StudioError as exc:
        out(f"  refused       {exc.message}\n")
        return 1
    seconds = excerpt.source.duration_s
    estimate = eleven.estimate_credits(seconds)
    documented = int(-(-seconds * DOCUMENTED_CREDITS_PER_MINUTE // 60))
    out(f"  estimate      {estimate} credits (Studio planning rate {settings.credits_per_minute}/min); "
        f"{documented} at the documented {DOCUMENTED_CREDITS_PER_MINUTE}/min\n")
    separation = studio.separator.unavailable_reason() if studio.separator.separates else "separation is switched off"
    if signature is None:
        out("\nCannot convert until the persona has a designed voice. Nothing was sent.\n")
        return 1
    if source["kind"] == "library":
        out(f"  separation    {'ready' if separation is None else 'NOT available: ' + separation}"
            f"{' (stems already cached)' if stems is not None else ''}\n")
        if separation is not None:
            out("\nA whole song is never sent: install the separation environment (docs/SETUP.md, section 2), or use --upload-id.\n")
            return 1
    if hold is not None:
        out(f"\nNothing would be sent to ElevenLabs: {hold}.\n")
        return 1
    if stems is not None:
        with tempfile.TemporaryDirectory(prefix="trial-", dir=_work(settings)) as tmp:
            vocal_path = Path(tmp) / "vocal.wav"
            audio.write_wav(vocal_path, stems["vocals"])
            plan = studio.voice.plan(persona, provider="elevenlabs", seconds=seconds, vocal_path=str(vocal_path), seed=args.seed)
    else:
        plan = studio.voice.plan(persona, provider="elevenlabs", seconds=seconds, seed=args.seed)
    if not has_key:
        out("  balance       unknown: there is no key in services/studio/.env yet\n\nDry run: nothing was sent.\n")
        return 0 if not args.yes else 2
    try:
        sub = eleven.subscription(max_age_s=15.0)
        out(f"  balance       plan {sub.tier}, {sub.remaining} of {sub.character_limit} credits left; "
            f"Studio spent {ledger.month_spent(eleven.account)} this period (cap {ledger.month_cap}, reserve {ledger.live_reserve})\n")
    except (ProviderError, LiveDisabled) as exc:
        out(f"  balance       could not be read: {exc}\n")
    if eleven.simulated:
        out("  server        a local test server, not ElevenLabs: the result is labelled mock\n")
    if plan.cached:
        out("  cache         this exact conversion is cached: it costs 0 credits and nothing is sent\n")
    if not plan.allowed:
        out(f"\nRefused: {plan.reason}\nNothing was sent.\n")
        return 1
    cost_words = "0 credits (cached)" if plan.cached else f"about {estimate} credits"
    if not _confirm(args.yes, f"Convert {seconds:g} s for {persona.id}, {cost_words}?", ask):
        out("\nDry run: nothing was spent. Run again with --yes to convert.\n")
        return 0

    performance_id = uuid.uuid4().hex
    try:
        performance = run_performance(studio, request, performance_id, lambda stage: out(f"  ... {stage}\n"))
    except StudioError as exc:
        out(f"\nNot converted ({exc.code}): {exc.message}\n")
        return 1
    manifest = performance.to_dict()
    provenance: dict[str, Any] = manifest.get("provenance") or {}
    out(f"\nDone: performance {performance_id}\n")
    out(f"  folder        {settings.performances_dir / performance_id}\n")
    out(f"  origin        {performance.origin} ({provenance.get('label')}), provider {performance.provider}\n")
    out(f"  credits       estimated {performance.credits_estimated}, charged {performance.credits_charged}\n")
    out(f"  provenance    {json.dumps({k: provenance.get(k) for k in ('label', 'model', 'voice_id', 'mode', 'generated_at', 'request_id', 'character_cost')})}\n")
    if performance.credits_charged and performance.credits_estimated and performance.credits_charged != performance.credits_estimated:
        rate = round(performance.credits_charged * 60 / max(1e-6, seconds))
        out(f"  note          measured about {rate} credits a minute; set STUDIO_CREDITS_PER_MINUTE={rate} in .env for closer estimates\n")
    return 0


def _work(settings: Settings) -> Path:
    settings.work_dir.mkdir(parents=True, exist_ok=True)
    return settings.work_dir


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
