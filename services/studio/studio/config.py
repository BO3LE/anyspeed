"""Settings of the Studio service.

Everything comes from environment variables (and the same names in ``services/studio/.env``), with
one exception: the ElevenLabs API key is read **only** from ``services/studio/.env``, which is
git-ignored. A key exported in the shell is ignored on purpose.

The defaults spend nothing: live conversion is off, no base URL is configured, and there is no key.
"""
from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping
from urllib.parse import urlsplit

STUDIO_DIR = Path(__file__).resolve().parents[1]          # services/studio
REPO_ROOT = STUDIO_DIR.parents[1]

BIND_HOST = "127.0.0.1"                                   # fixed: the Studio is local only
DEFAULT_PORT = 8100
ENV_FILE = STUDIO_DIR / ".env"
KEY_NAME = "ELEVENLABS_API_KEY"

# Budget defaults, from the plan in docs/PERSONA_ROADMAP.md section 5.5 (10,000 credits a month):
# 600 are planned for voice design, which happens outside the Studio, and 900 are unallocated,
# which leaves 8,500 for the Studio; 1,800 of those are the live reserve for the presentation.
DEFAULT_MONTH_CAP = 8500
DEFAULT_LIVE_RESERVE = 1800
# Voice Changer is documented at 1,000 credits per minute on the pricing page (read again on 20 December
# 2026; the API pricing page now gives $0.12 a minute and no credit figure). Estimates keep the older,
# higher planning figure of 1,200 until a real call measures it: an estimate errs on the safe side.
DEFAULT_CREDITS_PER_MINUTE = 1200
# Documented input limits of the Voice Changer (roadmap 3.1): under 50 MB, up to 5 minutes.
DEFAULT_MAX_UPLOAD_MB = 50
MAX_LONG_SECONDS = 300.0


class Secret:
    """A value that never shows up in a repr, a log line or an error message."""

    __slots__ = ("_value",)

    def __init__(self, value: str = ""):
        self._value = value or ""

    def reveal(self) -> str:
        return self._value

    def __bool__(self) -> bool:
        return bool(self._value)

    def __repr__(self) -> str:
        return "Secret(set)" if self._value else "Secret(empty)"

    __str__ = __repr__


def read_env_file(path: Path) -> dict[str, str]:
    """Parse ``KEY=value`` lines. Blank lines and ``#`` comments are skipped; quotes are stripped."""
    out: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            out[key] = value
    return out


def url_host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def is_loopback_url(url: str) -> bool:
    """True for http(s)://127.0.0.1, ::1 or localhost: a server on this machine."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return False
    host = (parts.hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_elevenlabs_url(url: str) -> bool:
    """True for https://api.elevenlabs.io and the documented regional API hosts under elevenlabs.io."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == "elevenlabs.io" or host.endswith(".elevenlabs.io"))


def _flag(value: str | None) -> bool:
    return (value or "").strip() == "1"


def _int(name: str, value: str | None, default: int, *, minimum: int = 0) -> int:
    if value is None or not value.strip():
        return default
    try:
        number = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a whole number, got {value!r}") from exc
    if number < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {number}")
    return number


def _default_separation_python() -> Path:
    # a virtualenv keeps its interpreter in bin/ (macOS, Linux) or Scripts/ (Windows)
    venv = STUDIO_DIR / ".venv-separation"
    windows = venv / "Scripts" / "python.exe"
    return windows if windows.exists() else venv / "bin" / "python"


def _path(value: str | None, default: Path) -> Path:
    # absolute, but symlinks are kept: a virtualenv's python is a link, and following it would leave the virtualenv
    return Path(os.path.abspath(Path(value).expanduser())) if value and value.strip() else default


@dataclass(frozen=True)
class Settings:
    port: int = DEFAULT_PORT
    data_dir: Path = STUDIO_DIR / "var"
    personas_dir: Path = REPO_ROOT / "personas"
    tracks_json: Path = REPO_ROOT / "services" / "api" / "data" / "tracks.json"
    library_audio_dir: Path = REPO_ROOT / "data" / "library" / "previews"
    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")
    # --- ElevenLabs: everything here defaults to "nothing can be spent" ---
    live: bool = False                       # STUDIO_ELEVENLABS_LIVE=1 switches live conversion on for this run
    presentation: bool = False               # STUDIO_PRESENTATION=1 lets live calls draw on the live reserve
    elevenlabs_base_url: str = ""            # STUDIO_ELEVENLABS_BASE_URL; empty means the provider cannot call anything
    elevenlabs_api_key: Secret = field(default_factory=Secret)
    elevenlabs_timeout_s: float = 120.0
    month_cap: int = DEFAULT_MONTH_CAP
    live_reserve: int = DEFAULT_LIVE_RESERVE
    credits_per_minute: int = DEFAULT_CREDITS_PER_MINUTE
    # --- limits ---
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_MB * 1024 * 1024
    max_long_seconds: float = MAX_LONG_SECONDS
    # --- pipeline ---
    separator: str = "auto"                  # "auto"/"demucs": Demucs when installed; "pass-through": never separate
    separation_python: Path = _default_separation_python()     # PyTorch and Demucs live here, not in .venv
    models_dir: Path = STUDIO_DIR / "models"                                         # the Demucs weights, fetched once
    separation_model: str = "htdemucs"
    separation_threads: int = 4              # the contract's limit of four cores per phase
    separation_timeout_s: float = 600.0
    separation_device: str = "cpu"           # "mps" can be tried on Apple Silicon
    separate_recordings: bool = False        # uploads are clean vocals unless this says they are full songs
    min_vocal_share: float = 0.01            # below this part of a song's energy in the vocal stem, nothing is sent for paid conversion
    output_format: str = "wav"               # "wav" (exact timing) or "mp3"
    extra_allowed_licenses: tuple[str, ...] = ()   # licence URL prefixes the team has cleared by hand
    inline_jobs: bool = False                # run jobs inside the request (tests)

    def __post_init__(self) -> None:
        if self.live_reserve > self.month_cap:
            raise ValueError("STUDIO_LIVE_RESERVE cannot be larger than STUDIO_MONTH_CAP")
        if self.output_format not in ("wav", "mp3"):
            raise ValueError("STUDIO_OUTPUT_FORMAT is 'wav' or 'mp3'")
        if self.separator not in ("auto", "pass-through", "demucs"):
            raise ValueError("STUDIO_SEPARATOR is 'auto', 'demucs' or 'pass-through'")
        if self.separation_device not in ("cpu", "mps"):
            raise ValueError("STUDIO_SEPARATION_DEVICE is 'cpu' or 'mps'")
        if not 0.0 <= self.min_vocal_share < 1.0:
            raise ValueError("STUDIO_MIN_VOCAL_SHARE is a fraction between 0 and 1")
        if not 1 <= self.separation_threads <= 64:
            raise ValueError("STUDIO_SEPARATION_THREADS is a small whole number")

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def performances_dir(self) -> Path:
        return self.data_dir / "performances"

    @property
    def work_dir(self) -> Path:
        return self.data_dir / "work"

    @property
    def stems_dir(self) -> Path:
        return self.data_dir / "stems"

    @property
    def ledger_path(self) -> Path:
        return self.data_dir / "ledger.sqlite3"

    @classmethod
    def load(cls, environ: Mapping[str, str] | None = None, env_file: Path | None = ENV_FILE) -> "Settings":
        """Build the settings from the process environment and the ``.env`` file.

        The environment wins over the file for every ``STUDIO_*`` name. The API key is taken from
        the file only.
        """
        env = dict(os.environ if environ is None else environ)
        file_values = read_env_file(env_file) if env_file is not None else {}

        def get(name: str) -> str | None:
            return env.get(name, file_values.get(name))

        origins = get("STUDIO_CORS_ORIGINS")
        extra = get("STUDIO_EXTRA_ALLOWED_LICENSES")
        timeout = get("STUDIO_ELEVENLABS_TIMEOUT_S")
        return cls(
            port=_int("STUDIO_PORT", get("STUDIO_PORT"), DEFAULT_PORT, minimum=1),
            data_dir=_path(get("STUDIO_DATA_DIR"), STUDIO_DIR / "var"),
            personas_dir=_path(get("STUDIO_PERSONAS_DIR"), REPO_ROOT / "personas"),
            tracks_json=_path(get("STUDIO_TRACKS_JSON"), REPO_ROOT / "services" / "api" / "data" / "tracks.json"),
            library_audio_dir=_path(get("STUDIO_LIBRARY_AUDIO_DIR"), REPO_ROOT / "data" / "library" / "previews"),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()) if origins else cls.cors_origins,
            live=_flag(get("STUDIO_ELEVENLABS_LIVE")),
            presentation=_flag(get("STUDIO_PRESENTATION")),
            elevenlabs_base_url=(get("STUDIO_ELEVENLABS_BASE_URL") or "").strip().rstrip("/"),
            elevenlabs_api_key=Secret(file_values.get(KEY_NAME, "").strip()),
            elevenlabs_timeout_s=float(timeout) if timeout else 120.0,
            month_cap=_int("STUDIO_MONTH_CAP", get("STUDIO_MONTH_CAP"), DEFAULT_MONTH_CAP),
            live_reserve=_int("STUDIO_LIVE_RESERVE", get("STUDIO_LIVE_RESERVE"), DEFAULT_LIVE_RESERVE),
            credits_per_minute=_int("STUDIO_CREDITS_PER_MINUTE", get("STUDIO_CREDITS_PER_MINUTE"), DEFAULT_CREDITS_PER_MINUTE, minimum=1),
            max_upload_bytes=_int("STUDIO_MAX_UPLOAD_MB", get("STUDIO_MAX_UPLOAD_MB"), DEFAULT_MAX_UPLOAD_MB, minimum=1) * 1024 * 1024,
            separator=(get("STUDIO_SEPARATOR") or "auto").strip(),
            separation_python=_path(get("STUDIO_SEPARATION_PYTHON"), _default_separation_python()),
            models_dir=_path(get("STUDIO_MODELS_DIR"), STUDIO_DIR / "models"),
            separation_model=(get("STUDIO_SEPARATION_MODEL") or "htdemucs").strip(),
            separation_threads=_int("STUDIO_SEPARATION_THREADS", get("STUDIO_SEPARATION_THREADS"), 4, minimum=1),
            separation_timeout_s=float(get("STUDIO_SEPARATION_TIMEOUT_S") or 600.0),
            separation_device=(get("STUDIO_SEPARATION_DEVICE") or "cpu").strip(),
            separate_recordings=_flag(get("STUDIO_SEPARATE_RECORDINGS")),
            min_vocal_share=float(get("STUDIO_MIN_VOCAL_SHARE") or 0.01),
            output_format=(get("STUDIO_OUTPUT_FORMAT") or "wav").strip(),
            extra_allowed_licenses=tuple(p.strip() for p in extra.split(",") if p.strip()) if extra else (),
        )
