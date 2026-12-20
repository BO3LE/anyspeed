"""Shared data structures of the persona studio.

The document is the source of truth: ``docs/STUDIO_CONTRACT.md``. Change it first, then this
module and its TypeScript mirror (``apps/web/src/lib/stage/contract.ts``) together.

Standard library only, so every package can import it: the Studio service, the maqam engine, the
viseme analyser and their tests. Audio never travels through these types as JSON; where a result
carries samples (``MaqamResult.audio``) it is a NumPy float32 mono array and typed ``Any`` here.

Conventions: times in seconds, pitch in Hz, intervals in cents (1200 per octave), levels 0..1.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

__all__ = [
    "CONTRACT_VERSION", "PERSONA_IDS", "PERSONA_ID_PATTERN", "MAQAM_IDS", "VISEME_IDS", "ORIGINS", "PROVIDERS", "BACKINGS",
    "SOURCE_KINDS", "STUDIO_ERROR_CODES", "VOCAL_SAMPLE_RATE", "MAX_PREVIEW_SECONDS", "ELEVENLABS_ATTRIBUTION",
    "ContractError", "Persona", "PitchTrack", "Note", "MaqamSpec", "MaqamResult", "VisemeCue", "VisemeTrack",
    "ExpressionTrack", "Conversion", "Source", "Performance", "VoiceProvider", "cents", "is_persona_id",
    "TONIC_NOTES", "tonic_note_hz",
]

# 1.1 only adds to 1.0, and 1.2 only adds to 1.1: everything written for an earlier version still reads and validates.
# 1.2: the Studio lists the library tracks a persona may sing (GET /v1/tracks) and a performance may
# name the unchanged excerpt it was made from (`Performance.original_url`).
# 1.3: a performance request may name its tonic as a note (`tonic_note`, one of TONIC_NOTES) instead of in Hz.
CONTRACT_VERSION = "1.3"

# The built-in personas. A persona id is a lower-case slug and the name of its folder under
# personas/, so a new character is a new folder: PERSONA_ID_PATTERN says what an id may be.
PERSONA_IDS = ("rashed", "layan", "zayn", "nova")
PERSONA_ID_PATTERN = r"[a-z][a-z0-9-]{1,31}"
MAQAM_IDS = ("nahawand", "hijaz", "rast", "bayati", "saba")
# Oculus viseme set. A model's morph targets are named "viseme_" + id (viseme_sil, viseme_PP, ...).
VISEME_IDS = ("sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "I", "O", "U")
# Where a performance's voice came from. "mock" is development data and must never be shown as a real conversion.
ORIGINS = ("live", "cached", "local", "mock")
PROVIDERS = ("elevenlabs", "local-dsp", "seed-vc", "mock")
BACKINGS = ("full", "reduced")              # reduced: drums, bass and a drone; the harmony stem is muted
SOURCE_KINDS = ("library", "recording", "sample")
# The `code` of the Studio service's error body, {"error": {"code": ..., "message": ...}}.
STUDIO_ERROR_CODES = ("bad_request", "not_found", "unknown_persona", "unknown_maqam", "too_long", "license_forbids_changes",
                      "live_disabled", "budget_exceeded", "provider_unavailable", "copyrighted_material", "upload_too_large",
                      "internal_error")

VOCAL_SAMPLE_RATE = 44100                   # vocals between stages: mono float32 at this rate
MAX_PREVIEW_SECONDS = 15.0                  # longer input is refused unless a request says otherwise
ELEVENLABS_ATTRIBUTION = "Voice conversion: elevenlabs.io"   # required on anything made with the Free plan
# Contract 1.3: the twelve names a tonic may be chosen by, C first. Sharps and flats of the same pitch
# ("Db" for "C#") are accepted too; a tonic is a pitch class, so any octave gives the same retuning.
TONIC_NOTES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
_NOTE_STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ACCIDENTALS = {"": 0, "#": 1, "\u266f": 1, "b": -1, "\u266d": -1}


class ContractError(ValueError):
    """A value does not follow docs/STUDIO_CONTRACT.md."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ContractError(message)


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _tag(data: dict, schema: str) -> None:
    _need(isinstance(data, dict), f"{schema}: expected an object")
    _need(data.get("schema") == schema, f"expected schema {schema!r}, got {data.get('schema')!r}")


def is_persona_id(value: Any) -> bool:
    """True for a well-formed persona id (built in or not): 2 to 32 of a-z, 0-9 and "-", starting with a letter."""
    return isinstance(value, str) and re.fullmatch(PERSONA_ID_PATTERN, value) is not None


def cents(f_hz: float, reference_hz: float) -> float:
    """Interval from ``reference_hz`` up to ``f_hz``, in cents."""
    return 1200.0 * math.log2(f_hz / reference_hz)


def tonic_note_hz(name: str, octave: int = 3) -> float:
    """Frequency of a tonic named as a note (contract 1.3), equal temperament with A4 = 440 Hz.

    ``name`` is a letter A to G with an optional sharp or flat (``#``, ``b``, or the signs), e.g.
    ``"D"``, ``"F#"``, ``"Eb"``; case of the letter is ignored. ``octave`` is scientific pitch
    notation (C3 = 130.81 Hz). Raises ContractError for anything else."""
    _need(isinstance(name, str), "a tonic note is a string such as 'D' or 'Eb'")
    text = name.strip()
    _need(1 <= len(text) <= 2 and text[:1].upper() in _NOTE_STEPS and text[1:] in _ACCIDENTALS,
          f"unknown tonic note {name!r}; use one of {', '.join(TONIC_NOTES)}")
    _need(isinstance(octave, int) and not isinstance(octave, bool) and 0 <= octave <= 8, "octave must be 0..8")
    semitones_from_a4 = _NOTE_STEPS[text[0].upper()] + _ACCIDENTALS[text[1:]] - 9 + 12 * (octave - 4)
    return 440.0 * 2.0 ** (semitones_from_a4 / 12.0)


@dataclass(frozen=True)
class Persona:
    """Who a persona is (personas/<id>/persona.json). Voice and avatar live in their own files."""

    id: str
    name: str
    style: str
    voice_brief: str
    order: int
    fictional: bool = True

    SCHEMA = "anyspeed.persona/1"

    def __post_init__(self) -> None:
        _need(is_persona_id(self.id), f"not a persona id: {self.id!r} (a lower-case slug such as 'rashed')")
        _need(self.fictional is True, "personas are original fictional characters")

    def to_dict(self) -> dict:
        return {"schema": self.SCHEMA, "id": self.id, "name": self.name, "style": self.style, "voice_brief": self.voice_brief,
                "order": self.order, "fictional": self.fictional}

    @classmethod
    def from_dict(cls, data: dict) -> "Persona":
        _tag(data, cls.SCHEMA)
        return cls(data["id"], data["name"], data["style"], data["voice_brief"], int(data["order"]), bool(data.get("fictional", True)))


@dataclass(frozen=True)
class PitchTrack:
    """A pitch curve: ``f0_hz[i]`` is the pitch at ``i * hop_s``; 0 means unvoiced. ``rms`` is the level, 0..1."""

    hop_s: float
    f0_hz: tuple[float, ...]
    rms: tuple[float, ...] | None = None

    SCHEMA = "anyspeed.pitch/1"

    def __post_init__(self) -> None:
        _need(_finite(self.hop_s) and self.hop_s > 0, "hop_s must be positive")
        _need(all(_finite(f) and f >= 0 for f in self.f0_hz), "f0_hz holds finite values, 0 for unvoiced")
        if self.rms is not None:
            _need(len(self.rms) == len(self.f0_hz), "rms and f0_hz must have the same length")
            _need(all(_finite(r) and 0 <= r <= 1 for r in self.rms), "rms is 0..1")

    @property
    def duration_s(self) -> float:
        return len(self.f0_hz) * self.hop_s

    def to_dict(self) -> dict:
        out: dict = {"schema": self.SCHEMA, "hop_s": self.hop_s, "f0_hz": list(self.f0_hz)}
        if self.rms is not None:
            out["rms"] = list(self.rms)
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "PitchTrack":
        _tag(data, cls.SCHEMA)
        rms = data.get("rms")
        return cls(float(data["hop_s"]), tuple(float(f) for f in data["f0_hz"]), None if rms is None else tuple(float(r) for r in rms))


@dataclass(frozen=True)
class Note:
    """One sung note. ``cents`` is its centre relative to the tonic (not folded into one octave);
    ``degree`` is the index of the scale degree it belongs to, when one was assigned."""

    start_s: float
    end_s: float
    f0_hz: float
    cents: float | None = None
    degree: int | None = None

    def __post_init__(self) -> None:
        _need(_finite(self.start_s) and _finite(self.end_s) and self.end_s > self.start_s >= 0, "a note needs 0 <= start_s < end_s")
        _need(_finite(self.f0_hz) and self.f0_hz > 0, "a note has a positive f0_hz")

    def to_dict(self) -> dict:
        return {"start_s": self.start_s, "end_s": self.end_s, "f0_hz": self.f0_hz, "cents": self.cents, "degree": self.degree}

    @classmethod
    def from_dict(cls, data: dict) -> "Note":
        return cls(float(data["start_s"]), float(data["end_s"]), float(data["f0_hz"]),
                   None if data.get("cents") is None else float(data["cents"]), None if data.get("degree") is None else int(data["degree"]))


@dataclass(frozen=True)
class MaqamSpec:
    """A maqam as the engine uses it: its degrees in cents above the tonic, lowest first, within one octave.

    ``flavour`` names the tuning variant the degrees belong to ("nominal" or a regional one).
    ``backing`` says which arrangement the mix may use with it.
    """

    id: str
    name: str
    degrees_cents: tuple[float, ...]
    backing: str
    flavour: str = "nominal"

    SCHEMA = "anyspeed.maqam/1"

    def __post_init__(self) -> None:
        _need(self.id in MAQAM_IDS, f"unknown maqam id {self.id!r}")
        _need(self.backing in BACKINGS, f"backing is one of {BACKINGS}")
        d = self.degrees_cents
        _need(len(d) >= 5 and d[0] == 0 and all(_finite(x) for x in d), "degrees start at 0 and are finite")
        _need(all(a < b for a, b in zip(d, d[1:])) and d[-1] < 1200, "degrees rise and stay below the octave")

    def to_dict(self) -> dict:
        return {"schema": self.SCHEMA, "id": self.id, "name": self.name, "degrees_cents": list(self.degrees_cents),
                "backing": self.backing, "flavour": self.flavour}

    @classmethod
    def from_dict(cls, data: dict) -> "MaqamSpec":
        _tag(data, cls.SCHEMA)
        return cls(data["id"], data["name"], tuple(float(x) for x in data["degrees_cents"]), data["backing"], data.get("flavour", "nominal"))


@dataclass
class MaqamResult:
    """What the maqam engine returns for one vocal (it stays inside Python; only its notes go to JSON).

    ``audio``: NumPy float32 mono at ``sample_rate``, the same length as the input within one frame.
    ``within_15_cents``: share of output note centres within 15 cents of their target degree (0..1),
    or None when no note could be measured. ``warnings`` says in plain words what could not be done.
    """

    audio: Any
    sample_rate: int
    maqam_id: str
    tonic_hz: float
    tonic_detected: bool                     # False when the caller supplied the tonic
    notes_before: list[Note]
    notes_after: list[Note]
    within_15_cents: float | None
    source_mode: str | None = None           # what the engine took the source scale to be, e.g. "minor"
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        _need(self.maqam_id in MAQAM_IDS, f"unknown maqam id {self.maqam_id!r}")
        _need(_finite(self.tonic_hz) and self.tonic_hz > 0, "tonic_hz must be positive")
        _need(self.within_15_cents is None or 0 <= self.within_15_cents <= 1, "within_15_cents is 0..1")


@dataclass(frozen=True)
class VisemeCue:
    """From ``t`` on, the mouth shape is ``v`` with weight ``w`` (0..1), until the next cue."""

    t: float
    v: str
    w: float = 1.0

    def __post_init__(self) -> None:
        _need(_finite(self.t) and self.t >= 0, "a cue time is >= 0")
        _need(self.v in VISEME_IDS, f"unknown viseme {self.v!r}")
        _need(_finite(self.w) and 0 <= self.w <= 1, "a cue weight is 0..1")


@dataclass(frozen=True)
class VisemeTrack:
    """The mouth-shape track of one performance. Cues are in time order; the first is at 0."""

    duration_s: float
    cues: tuple[VisemeCue, ...]

    SCHEMA = "anyspeed.visemes/1"

    def __post_init__(self) -> None:
        _need(_finite(self.duration_s) and self.duration_s > 0, "duration_s must be positive")
        _need(len(self.cues) > 0 and self.cues[0].t == 0, "the first cue is at t = 0")
        _need(all(a.t < b.t for a, b in zip(self.cues, self.cues[1:])), "cues are in strictly rising time order")
        _need(self.cues[-1].t < self.duration_s, "cues lie inside the performance")

    def to_dict(self) -> dict:
        return {"schema": self.SCHEMA, "duration_s": self.duration_s, "cues": [{"t": c.t, "v": c.v, "w": c.w} for c in self.cues]}

    @classmethod
    def from_dict(cls, data: dict) -> "VisemeTrack":
        _tag(data, cls.SCHEMA)
        return cls(float(data["duration_s"]), tuple(VisemeCue(float(c["t"]), c["v"], float(c.get("w", 1.0))) for c in data["cues"]))


@dataclass(frozen=True)
class ExpressionTrack:
    """What drives brows, eyes and head. ``energy[i]`` (0..1) and ``pitch[i]`` belong to time ``i * hop_s``.

    ``pitch`` is the melody relative to the clip's median, in octaves clipped to -1..1; None where unvoiced.
    ``onsets_s`` are note starts.
    """

    hop_s: float
    energy: tuple[float, ...]
    pitch: tuple[float | None, ...]
    onsets_s: tuple[float, ...] = ()

    SCHEMA = "anyspeed.expression/1"

    def __post_init__(self) -> None:
        _need(_finite(self.hop_s) and self.hop_s > 0, "hop_s must be positive")
        _need(len(self.energy) == len(self.pitch), "energy and pitch must have the same length")
        _need(all(_finite(e) and 0 <= e <= 1 for e in self.energy), "energy is 0..1")
        _need(all(p is None or (_finite(p) and -1 <= p <= 1) for p in self.pitch), "pitch is -1..1 or null")
        _need(all(_finite(t) and t >= 0 for t in self.onsets_s) and list(self.onsets_s) == sorted(self.onsets_s), "onsets are sorted times")

    def to_dict(self) -> dict:
        return {"schema": self.SCHEMA, "hop_s": self.hop_s, "energy": list(self.energy), "pitch": list(self.pitch), "onsets_s": list(self.onsets_s)}

    @classmethod
    def from_dict(cls, data: dict) -> "ExpressionTrack":
        _tag(data, cls.SCHEMA)
        return cls(float(data["hop_s"]), tuple(float(e) for e in data["energy"]),
                   tuple(None if p is None else float(p) for p in data["pitch"]), tuple(float(t) for t in data.get("onsets_s", ())))


@dataclass(frozen=True)
class Conversion:
    """What a voice provider returns for one vocal. ``credits_charged`` is None until the account's
    balance change has been read; local and mock providers charge 0."""

    audio_path: str
    provider: str
    origin: str
    seconds: float
    cache_key: str
    credits_estimated: int = 0
    credits_charged: int | None = 0
    model: str | None = None
    voice_id: str | None = None
    seed: int | None = None

    def __post_init__(self) -> None:
        _need(self.provider in PROVIDERS, f"unknown provider {self.provider!r}")
        _need(self.origin in ORIGINS, f"unknown origin {self.origin!r}")
        _need((self.origin in ("live", "cached")) == (self.provider == "elevenlabs"),
              "live and cached mean ElevenLabs; every other provider is local or mock")
        _need(self.provider != "mock" or self.origin == "mock", "the mock provider's results are labelled mock")
        _need(self.credits_estimated >= 0 and (self.credits_charged is None or self.credits_charged >= 0), "credits are not negative")


@dataclass(frozen=True)
class Source:
    """Where the sung excerpt came from, with the licence that allows changing it."""

    kind: str
    title: str
    license: str
    start_s: float = 0.0
    duration_s: float = MAX_PREVIEW_SECONDS
    artist: str | None = None
    license_url: str | None = None
    track_id: str | None = None              # the library id, for kind "library"

    def __post_init__(self) -> None:
        _need(self.kind in SOURCE_KINDS, f"source kind is one of {SOURCE_KINDS}")
        _need(bool(self.license), "a source states its licence")
        _need(self.kind != "library" or bool(self.track_id), "a library source names its track")
        _need(_finite(self.start_s) and self.start_s >= 0 and _finite(self.duration_s) and self.duration_s > 0, "start_s >= 0 and duration_s > 0")

    def to_dict(self) -> dict:
        return {"kind": self.kind, "title": self.title, "artist": self.artist, "license": self.license, "license_url": self.license_url,
                "track_id": self.track_id, "start_s": self.start_s, "duration_s": self.duration_s}

    @classmethod
    def from_dict(cls, data: dict) -> "Source":
        return cls(data["kind"], data["title"], data["license"], float(data.get("start_s", 0.0)), float(data.get("duration_s", MAX_PREVIEW_SECONDS)),
                   data.get("artist"), data.get("license_url"), data.get("track_id"))


@dataclass(frozen=True)
class Performance:
    """One playable performance (performance.json): what the Stage page needs and nothing else.

    The ``*_url`` fields are relative to the manifest's own location unless they are absolute, so the
    same manifest works from the Studio service, a public folder or a demo pack. ``warnings`` says in
    plain words what could not be done (a step that was skipped, a fall-back that was taken); it is
    left out of the JSON when empty. ``original_url`` (since 1.2) is the unchanged excerpt of the
    source, with the same start and length as the performance, for comparing the two; null when
    there is none.
    """

    id: str
    persona_id: str
    source: Source
    audio_url: str
    duration_s: float
    visemes_url: str
    origin: str
    provider: str
    created_at: str                           # ISO 8601, UTC
    maqam_id: str | None = None
    audio_mime: str = "audio/mpeg"
    expression_url: str | None = None
    pitch_url: str | None = None
    credits_estimated: int | None = None
    credits_charged: int | None = None
    attribution: str | None = None
    warnings: tuple[str, ...] = ()
    original_url: str | None = None           # since 1.2: the source excerpt as it was, for comparison

    SCHEMA = "anyspeed.performance/1"

    def __post_init__(self) -> None:
        _need(is_persona_id(self.persona_id), f"not a persona id: {self.persona_id!r}")
        _need(isinstance(self.warnings, tuple) and all(isinstance(w, str) and w for w in self.warnings), "warnings are non-empty strings")
        _need(self.original_url is None or (isinstance(self.original_url, str) and bool(self.original_url)), "original_url is a path, an address or null")
        _need(self.maqam_id is None or self.maqam_id in MAQAM_IDS, f"unknown maqam id {self.maqam_id!r}")
        _need(self.origin in ORIGINS and self.provider in PROVIDERS, "unknown origin or provider")
        _need((self.origin in ("live", "cached")) == (self.provider == "elevenlabs"),
              "live and cached mean ElevenLabs; every other provider is local or mock")
        _need(self.provider != "elevenlabs" or self.attribution == ELEVENLABS_ATTRIBUTION, "ElevenLabs output carries its attribution")
        _need(_finite(self.duration_s) and self.duration_s > 0, "duration_s must be positive")

    def to_dict(self) -> dict:
        out = {"schema": self.SCHEMA, "id": self.id, "persona_id": self.persona_id, "maqam_id": self.maqam_id, "source": self.source.to_dict(),
               "audio_url": self.audio_url, "audio_mime": self.audio_mime, "duration_s": self.duration_s, "visemes_url": self.visemes_url,
               "expression_url": self.expression_url, "pitch_url": self.pitch_url, "origin": self.origin, "provider": self.provider,
               "credits_estimated": self.credits_estimated, "credits_charged": self.credits_charged, "attribution": self.attribution,
               "created_at": self.created_at, "original_url": self.original_url}
        if self.warnings:
            out["warnings"] = list(self.warnings)
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Performance":
        _tag(data, cls.SCHEMA)
        return cls(id=data["id"], persona_id=data["persona_id"], source=Source.from_dict(data["source"]), audio_url=data["audio_url"],
                   duration_s=float(data["duration_s"]), visemes_url=data["visemes_url"], origin=data["origin"], provider=data["provider"],
                   created_at=data["created_at"], maqam_id=data.get("maqam_id"), audio_mime=data.get("audio_mime", "audio/mpeg"),
                   expression_url=data.get("expression_url"), pitch_url=data.get("pitch_url"), credits_estimated=data.get("credits_estimated"),
                   credits_charged=data.get("credits_charged"), attribution=data.get("attribution"),
                   warnings=tuple(data.get("warnings") or ()), original_url=data.get("original_url"))


@runtime_checkable
class VoiceProvider(Protocol):
    """The only thing the rest of the system knows about a voice engine."""

    name: str                                 # one of PROVIDERS

    def available(self) -> bool: ...

    def estimate_credits(self, seconds: float) -> int: ...    # 0 for local and mock providers

    def convert(self, vocal_path: str, persona: Persona, *, seed: int) -> Conversion: ...
