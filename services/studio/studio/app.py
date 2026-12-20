"""The Studio's HTTP API (docs/STUDIO_CONTRACT.md, section 5).

Local only. Besides binding to 127.0.0.1, every request is checked: the ``Host`` header must be a
local one and a browser ``Origin`` must be the local web app's. Without that, any web page open in
the presenter's browser could ask this service to spend credits.
"""
from __future__ import annotations

import logging
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from anyspeed_contracts import PROVIDERS, TONIC_NOTES, ContractError, tonic_note_hz

from . import __version__, audio
from .cache import ConversionCache
from .config import BIND_HOST, Settings
from .errors import StudioError
from .jobs import JOB_ID, JobManager
from .ledger import Ledger
from .mix import IMPLEMENTATION as MIX_IMPLEMENTATION
from .personas import PersonaStore
from .pipeline import PerformanceRequest, Studio, prepare_vocal
from .providers import build_providers
from .providers.base import LiveDisabled, ProviderError
from .providers.elevenlabs import MAX_SEED
from .separate import build_separator, label as separator_label
from .sources import SourceResolver, check_window
from .stages import load_maqam, load_visemes
from .voice import AUTO, VoiceService

log = logging.getLogger("studio.app")

LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")
FILES = {
    "performance.json": "application/json",
    "visemes.json": "application/json",
    "expression.json": "application/json",
    "pitch.json": "application/json",
    "audio.wav": "audio/wav",
    "audio.mp3": "audio/mpeg",
    "original.wav": "audio/wav",              # contract 1.2: the unchanged excerpt, for comparison
    "original.mp3": "audio/mpeg",
}
TRACK_AUDIO_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}
ProviderFactory = Callable[[Settings, PersonaStore, Ledger], dict]


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def build_studio(settings: Settings, provider_factory: ProviderFactory = build_providers) -> tuple[Studio, PersonaStore, Ledger]:
    personas = PersonaStore(settings.personas_dir)
    ledger = Ledger(settings.ledger_path, month_cap=settings.month_cap, live_reserve=settings.live_reserve,
                    presentation=settings.presentation)
    voice = VoiceService(provider_factory(settings, personas, ledger), ConversionCache(settings.cache_dir), ledger)
    studio = Studio(settings=settings, sources=SourceResolver(settings), separator=build_separator(settings),
                    voice=voice, maqam=load_maqam(), visemes=load_visemes())
    return studio, personas, ledger


# ---------------------------------------------------------------- request parsing

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _flag(body: dict, name: str, default: bool) -> bool:
    value = body.get(name, default)
    if not isinstance(value, bool):                 # "true" or 1 is not consent: a flag is a real boolean
        raise StudioError("bad_request", f"{name} must be true or false.")
    return value


def _provider(body: dict) -> str:
    value = body.get("provider", AUTO)
    if value != AUTO and value not in PROVIDERS:
        raise StudioError("bad_request", f"provider must be 'auto' or one of {', '.join(PROVIDERS)}.")
    return value


def _seed(body: dict) -> int:
    value = body.get("seed", 0)
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_SEED:
        raise StudioError("bad_request", f"seed must be a whole number from 0 to {MAX_SEED}.")
    return value


def _optional_number(body: dict, name: str) -> float | None:
    value = body.get(name)
    if value is None:
        return None
    if not _is_number(value):
        raise StudioError("bad_request", f"{name} must be a number.")
    return float(value)


def parse_performance_request(body: Any, studio: Studio, personas: PersonaStore) -> PerformanceRequest:
    if not isinstance(body, dict):
        raise StudioError("bad_request", "The body must be a JSON object.")
    persona_id = body.get("persona_id")
    if not isinstance(persona_id, str):
        raise StudioError("bad_request", "persona_id is required.")
    persona = personas.get(persona_id).persona
    maqam_id = body.get("maqam_id")
    if maqam_id is not None:
        if not isinstance(maqam_id, str) or maqam_id not in {m.id for m in studio.maqam.impl.list_maqamat()}:
            raise StudioError("unknown_maqam", f"There is no maqam {maqam_id!r}.")
    allow_long = _flag(body, "allow_long", False)
    start_s = _optional_number(body, "start_s") or 0.0
    duration_s = _optional_number(body, "duration_s")
    check_window(start_s, duration_s, allow_long=allow_long, max_long_seconds=studio.settings.max_long_seconds)
    tonic_hz = _optional_number(body, "tonic_hz")
    if tonic_hz is not None and not 20.0 <= tonic_hz <= 2000.0:
        raise StudioError("bad_request", "tonic_hz must be between 20 and 2000.")
    tonic_note = body.get("tonic_note")
    if tonic_note is not None:                                   # contract 1.3: the tonic by name; any octave retunes the same
        if tonic_hz is not None:
            raise StudioError("bad_request", "Send tonic_hz or tonic_note, not both.")
        try:
            tonic_hz = tonic_note_hz(tonic_note)
        except ContractError:
            raise StudioError("bad_request", f"tonic_note must be one of {', '.join(TONIC_NOTES)}.") from None
    source = body.get("source")
    studio.sources.validate(source)
    return PerformanceRequest(persona=persona, source=dict(source), maqam_id=maqam_id, start_s=start_s, duration_s=duration_s,
                              provider=_provider(body), allow_live=_flag(body, "allow_live", False), allow_long=allow_long,
                              tonic_hz=tonic_hz, seed=_seed(body))


async def _json(request: Request) -> Any:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise StudioError("bad_request", "Send the body as application/json.", status=415)
    try:
        return await request.json()
    except ValueError:
        raise StudioError("bad_request", "The body is not valid JSON.") from None


# ---------------------------------------------------------------- the app

def create_app(settings: Settings | None = None, *, provider_factory: ProviderFactory = build_providers) -> FastAPI:
    settings = settings or Settings.load()
    studio, personas, ledger = build_studio(settings, provider_factory)
    jobs = JobManager(studio, inline=settings.inline_jobs)
    providers = studio.voice.providers
    eleven = providers["elevenlabs"]

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        jobs.shutdown()

    app = FastAPI(title="AnySpeed Studio", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.studio, app.state.jobs, app.state.ledger, app.state.personas = studio, jobs, ledger, personas

    own_origins = {f"http://{host}:{settings.port}" for host in LOCAL_HOSTS}
    allowed_origins = set(settings.cors_origins) | own_origins

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.headers.get("host", "")
        name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        if name not in LOCAL_HOSTS:
            return _error(403, "bad_request", "The Studio answers local requests only.")
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins:
            return _error(403, "bad_request", "This origin may not use the Studio.")
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "OPTIONS"],
                       allow_headers=["Content-Type"], max_age=600)

    @app.exception_handler(StudioError)
    async def _studio_error(_: Request, exc: StudioError):
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(ContractError)
    async def _contract_error(_: Request, exc: ContractError):
        return _error(400, "bad_request", str(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "bad_request"
        return _error(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error: %s", type(exc).__name__)
        return _error(500, "internal_error", "Something went wrong in the Studio.")

    # ------------------------------------------------------------ read-only endpoints

    @app.get("/health")
    def health():
        provider_state = {}
        for name in PROVIDERS:
            provider = providers[name]
            reason = provider.unavailable_reason()
            if name == "elevenlabs" and reason is None and eleven.simulated:
                reason = "connected to a local test server, not ElevenLabs: its results are labelled mock"
            provider_state[name] = {"available": provider.available(), "reason": reason}
        return {
            "ok": True,
            "version": __version__,
            "live": eleven.available(),
            "providers": provider_state,
            "stages": {
                "separate": separator_label(studio.separator),
                "voice": "auto: elevenlabs, then local-dsp",
                "pitch": studio.maqam.label,
                "maqam": studio.maqam.label,
                "mix": MIX_IMPLEMENTATION,
                "visemes": studio.visemes.label,
            },
        }

    @app.get("/v1/personas")
    def list_personas():
        out = []
        for entry in personas.list():
            voices = {}
            for name in PROVIDERS:
                provider = providers[name]
                if entry.voice is None and name != "mock":
                    ready, reason = False, entry.voice_problem
                elif not provider.available():
                    ready, reason = False, provider.unavailable_reason()
                    if name == "elevenlabs":                      # say the persona-specific reason when there is one
                        _, own = provider.readiness(entry.persona)
                        reason = own or reason
                else:
                    ready, reason = provider.readiness(entry.persona)
                voices[name] = {"ready": bool(ready), "reason": reason}
            out.append({"persona": entry.persona.to_dict(), "voices": voices, "avatar": entry.avatar})
        return {"personas": out}

    @app.get("/v1/maqamat")
    def list_maqamat():
        return {"maqamat": [spec.to_dict() for spec in studio.maqam.impl.list_maqamat()]}

    @app.get("/v1/credits")
    def credits():
        body = {"provider": "elevenlabs", "live": eleven.available(), "source": "ledger", "tier": None, "limit": None,
                "used": None, "remaining": None, "resets_at": None,
                "ledger": {"month_cap": ledger.month_cap, "month_spent": ledger.month_spent(eleven.account),
                           "live_reserve": ledger.live_reserve, "presentation": ledger.presentation}}
        if eleven.can_read_account():
            try:
                subscription = eleven.subscription(max_age_s=15.0)       # a read of the balance: costs no credits
            except (ProviderError, LiveDisabled) as exc:
                # The answer keeps the contract's shape (source "ledger"); the reason goes to the console.
                # These messages name the HTTP status and identifier only: never the key, never the provider's text.
                log.warning("the ElevenLabs account could not be read: %s", exc)
                subscription = None
            if subscription is not None:
                reset = subscription.next_reset_unix
                body.update({
                    "source": "mock" if eleven.simulated else "account",
                    "live": eleven.available(),
                    "tier": subscription.tier, "limit": subscription.character_limit, "used": subscription.character_count,
                    "remaining": subscription.remaining,
                    "resets_at": datetime.fromtimestamp(reset, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if reset else None,
                })
        return body

    # ------------------------------------------------------------ the library (contract 1.2)

    @app.get("/v1/tracks")
    def list_tracks():
        # Only what a persona may sing and what is on this machine. The page filters; there are no parameters.
        tracks, total = studio.sources.library.listing()
        return {"tracks": tracks, "eligible": len(tracks), "total": total}

    @app.get("/v1/tracks/{track_id}/audio")
    def track_audio(track_id: str):
        path = studio.sources.library.preview_path(track_id)      # not_found unless the track is in the list above
        return FileResponse(path, media_type=TRACK_AUDIO_TYPES.get(path.suffix.lower(), "audio/mpeg"))

    # ------------------------------------------------------------ estimate

    @app.post("/v1/estimate")
    async def estimate(request: Request):
        body = await _json(request)
        if not isinstance(body, dict):
            raise StudioError("bad_request", "The body must be a JSON object.")
        persona_id = body.get("persona_id")
        if not isinstance(persona_id, str):
            raise StudioError("bad_request", "persona_id is required.")
        persona = personas.get(persona_id).persona
        duration_s = _optional_number(body, "duration_s")
        if duration_s is None or duration_s <= 0:
            raise StudioError("bad_request", "duration_s is required and must be more than 0.")
        provider = _provider(body)
        allow_long = _flag(body, "allow_long", False)
        allow_live = _flag(body, "allow_live", True)           # an estimate asks "what if I agreed?"
        start_s = _optional_number(body, "start_s") or 0.0
        seed = _seed(body)
        label = provider if provider != AUTO else ("mock" if eleven.simulated else "elevenlabs")
        try:
            check_window(start_s, duration_s, allow_long=allow_long, max_long_seconds=settings.max_long_seconds)
        except StudioError as exc:
            if exc.code != "too_long":
                raise
            return {"provider": label, "credits": providers[provider].estimate_credits(duration_s) if provider != AUTO else eleven.estimate_credits(duration_s),
                    "cached": False, "allowed": False, "reason": exc.message}
        # With a source (contract 1.1) the excerpt is cut here so that `cached` is exact.
        source = body.get("source")
        stems, hold = None, None
        if source is not None:                                 # an estimate computes nothing heavy: a song's stems come from the cache
            probe = PerformanceRequest(persona=persona, source=dict(source) if isinstance(source, dict) else source, start_s=start_s,
                                       duration_s=duration_s, allow_long=allow_long, seed=seed)
            excerpt, stems, hold = prepare_vocal(studio, probe, heavy=False)
            duration_s = excerpt.source.duration_s
        if stems is None:                                      # no source, or a song that has not been separated yet
            plan = studio.voice.plan(persona, provider=provider, seconds=duration_s, seed=seed, allow_live=allow_live)
        else:
            settings.work_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="estimate-", dir=settings.work_dir) as tmp:
                vocal_path = Path(tmp) / "vocal.wav"
                audio.write_wav(vocal_path, stems["vocals"])
                plan = studio.voice.plan(persona, provider=provider, seconds=duration_s, vocal_path=str(vocal_path),
                                         seed=seed, allow_live=allow_live and hold is None)
        eleven_label = "mock" if eleven.simulated else "elevenlabs"
        served_from_cache = plan.cached and plan.provider == eleven_label      # an earlier conversion would simply be served
        if hold is not None and provider in (AUTO, "elevenlabs") and not served_from_cache:
            # credits are never spent on a whole mix or on next to nothing
            note = f"Nothing would be sent to ElevenLabs: {hold}."
            if provider == "elevenlabs":
                return {"provider": label, "credits": eleven.estimate_credits(duration_s), "cached": False, "allowed": False, "reason": note}
            # `plan` was made without leave to go live, so it already is the local plan for this very vocal
            return {"provider": plan.provider, "credits": plan.credits, "cached": plan.cached, "allowed": plan.allowed,
                    "reason": f"{note} The local timbre change would be used instead." if plan.allowed else plan.reason}
        return {"provider": plan.provider, "credits": plan.credits, "cached": plan.cached, "allowed": plan.allowed, "reason": plan.reason}

    # ------------------------------------------------------------ uploads

    @app.post("/v1/uploads")
    async def upload(request: Request):
        declared = request.headers.get("content-length")
        slack = 64 * 1024                                       # the multipart envelope around the file
        if declared is None or not declared.isdigit():
            raise StudioError("bad_request", "An upload needs a Content-Length.", status=411)
        if int(declared) > settings.max_upload_bytes + slack:
            raise StudioError("upload_too_large", f"The upload is larger than {settings.max_upload_bytes // (1024 * 1024)} MB.")
        if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
            raise StudioError("bad_request", "Send the recording as multipart/form-data with the fields 'file' and 'license'.", status=415)
        form = await request.form()
        upload_file = form.get("file")
        license_text = form.get("license")
        if upload_file is None or isinstance(upload_file, str):
            raise StudioError("bad_request", "The 'file' field is missing.")
        if not isinstance(license_text, str):
            raise StudioError("bad_request", "The 'license' field is missing.")
        data = await upload_file.read()
        meta = studio.sources.uploads.add(data, license_text=license_text, filename=upload_file.filename)
        return {"upload_id": meta["upload_id"], "duration_s": meta["duration_s"]}

    # ------------------------------------------------------------ performances

    @app.post("/v1/performances", status_code=202)
    async def create_performance(request: Request):
        parsed = parse_performance_request(await _json(request), studio, personas)
        if parsed.provider not in (AUTO, "elevenlabs"):
            chosen = providers[parsed.provider]
            if not chosen.available():
                raise StudioError("provider_unavailable", f"The provider {parsed.provider!r} cannot be used: {chosen.unavailable_reason()}.")
        refusal = studio.voice.early_refusal(parsed.persona, provider=parsed.provider, allow_live=parsed.allow_live)
        if refusal is not None:
            raise StudioError(refusal.code, refusal.message)
        return JSONResponse(status_code=202, content=jobs.submit(parsed).to_dict())

    @app.get("/v1/performances/{job_id}")
    def get_performance(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise StudioError("not_found", "There is no such performance.")
        return job.to_dict()

    @app.get("/v1/performances/{job_id}/files/{name}")
    def get_file(job_id: str, name: str):
        if not JOB_ID.match(job_id) or name not in FILES:
            raise StudioError("not_found", "There is no such file.")
        path = settings.performances_dir / job_id / name
        if not path.is_file():
            raise StudioError("not_found", "There is no such file.")
        return FileResponse(path, media_type=FILES[name])

    for skipped in personas.scan()[1]:                         # said once, at start: the folders are re-read on every request
        log.warning("persona folder %s is skipped: %s", skipped.folder, skipped.reason)
    log.info("Studio %s on http://%s:%d (live conversion %s)", __version__, BIND_HOST, settings.port, "ON" if eleven.live else "off")
    return app
