"""AnySpeed Recognition API (FastAPI).

Contract: docs/API_CONTRACT.md. The API holds both engines and the song
library in memory; it never stores uploaded audio.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import defaultdict, deque

# The network's matrix products are many small/tall ones; BLAS threading slows them down
# (measured: 4 ms per segment on one thread vs 5-8 ms with threads). Must be set before NumPy loads.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from anyspeed import __version__
from anyspeed.service import ENGINES, ClipError, Recognizer, summarize_run
from anyspeed.store import clean_client_id, store_from_env

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("anyspeed.api")

DATA_DIR = os.environ.get("ANYSPEED_DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
MAX_BODY_BYTES = 4 * 1024 * 1024
RATE_LIMIT = int(os.environ.get("ANYSPEED_RATE_LIMIT", "90"))      # identify calls per minute per client address
SOURCES = {"mic", "file", "speedlab"}

app = FastAPI(title="AnySpeed Recognition API", version=__version__, docs_url="/docs", redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
    max_age=86400,
)

_recognizer: Recognizer | None = None
_recognizer_lock = threading.Lock()
_store = store_from_env()
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def recognizer() -> Recognizer:
    """Load the engines once per process (kept warm between requests)."""
    global _recognizer
    if _recognizer is None:
        with _recognizer_lock:
            if _recognizer is None:
                t0 = time.perf_counter()
                _recognizer = Recognizer(DATA_DIR, audio_base_url=os.environ.get("AUDIO_BASE_URL"))
                log.info(json.dumps({"event": "engines_loaded", "ms": round((time.perf_counter() - t0) * 1000), "tracks": len(_recognizer.tracks)}))
    return _recognizer


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(ApiError)
async def _api_error(_: Request, exc: ApiError):
    return _error(exc.status, exc.code, exc.message)


@app.exception_handler(ClipError)
async def _clip_error(_: Request, exc: ClipError):
    return _error(exc.status, exc.code, str(exc))


@app.exception_handler(StarletteHTTPException)
async def _http_error(_: Request, exc: StarletteHTTPException):
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    return _error(exc.status_code, code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []) if p != "query")
    return _error(422, "invalid_parameter", f"{where}: {first.get('msg', 'invalid value')}")


@app.exception_handler(Exception)
async def _unhandled(_: Request, exc: Exception):
    log.exception("unhandled error: %s", exc)
    return _error(500, "internal_error", "Something went wrong while processing the request.")


def _client_address(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def _rate_limit(request: Request) -> None:
    now = time.monotonic()
    key = _client_address(request)
    with _hits_lock:
        q = _hits[key]
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            raise ApiError(429, "rate_limited", "Too many requests - wait a moment and try again.")
        q.append(now)
        if len(_hits) > 5000:                      # keep the table bounded
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60.0][:2500]:
                _hits.pop(k, None)


# ------------------------------------------------------------------- endpoints

@app.get("/")
def root():
    return {"name": "AnySpeed Recognition API", "version": __version__, "docs": "/docs", "health": "/health"}


@app.get("/health")
def health():
    return recognizer().health()


@app.get("/v1/stats")
def stats():
    return recognizer().stats(runs_total=_store.total())


@app.get("/v1/tracks")
def tracks(
    q: str | None = Query(default=None, max_length=100),
    genre: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return recognizer().list_tracks(q=q, genre=genre, limit=limit, offset=offset)


@app.get("/v1/tracks/{track_id}")
def track(track_id: str):
    t = recognizer().track_by_id.get(track_id)
    if t is None:
        raise ApiError(404, "track_not_found", f"No track with id {track_id!r} in the library.")
    return t


@app.post("/v1/identify")
async def identify(
    request: Request,
    source: str = Query(default="file"),
    debug: int = Query(default=1, ge=0, le=1),
    engines: str = Query(default="classic,peaknet", max_length=40),
    true_track_id: str | None = Query(default=None, max_length=16),
    true_speed: float | None = Query(default=None, gt=0.1, lt=10.0),
    true_pitch_st: float | None = Query(default=None, ge=-12.0, le=12.0),
    client_id: str | None = Query(default=None, max_length=64),
):
    _rate_limit(request)
    if source not in SOURCES:
        raise ApiError(422, "invalid_parameter", f"source must be one of {sorted(SOURCES)}")
    wanted = tuple(e for e in (s.strip() for s in engines.split(",")) if e)
    if not wanted or any(e not in ENGINES for e in wanted):
        raise ApiError(422, "invalid_parameter", f"engines must be a comma-separated subset of {list(ENGINES)}")

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise ApiError(413, "clip_too_large", "The clip is larger than 4 MB. Send up to 30 s of 8 kHz mono WAV.")
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise ApiError(413, "clip_too_large", "The clip is larger than 4 MB. Send up to 30 s of 8 kHz mono WAV.")
    if not body:
        raise ApiError(422, "empty_body", "Send the clip as the request body (Content-Type: audio/wav).")

    rec = recognizer()
    truth = None
    if true_track_id is not None or true_speed is not None or true_pitch_st is not None:
        if true_track_id is not None and true_track_id not in rec.track_by_id:
            raise ApiError(422, "invalid_parameter", f"true_track_id {true_track_id!r} is not in the library")
        truth = {
            "track_id": true_track_id,
            "speed": true_speed if true_speed is not None else 1.0,
            "pitch_st": true_pitch_st if true_pitch_st is not None else 0.0,
        }

    resp = rec.identify(body, source=source, debug=bool(debug), engines=wanted, truth=truth)
    summary = summarize_run(resp)
    _store.add(summary, clean_client_id(client_id))
    log.info(json.dumps({"event": "identify", "bytes": len(body), **summary}, separators=(",", ":")))
    return resp


@app.get("/v1/history")
def history(client_id: str | None = Query(default=None, max_length=64), limit: int = Query(default=50, ge=1, le=200)):
    if not _store.persistent:
        return {"persistent": False, "items": []}
    cid = clean_client_id(client_id)
    if client_id and cid is None:
        raise ApiError(422, "invalid_parameter", "client_id must be 8-64 characters of A-Z, a-z, 0-9, _ or -")
    return {"persistent": True, "items": _store.recent(cid, limit)}


@app.get("/v1/eval")
def evaluation():
    data = recognizer().eval
    if data is None:
        raise ApiError(404, "eval_unavailable", "The evaluation has not been generated yet (pipeline/evaluate.py).")
    return data
