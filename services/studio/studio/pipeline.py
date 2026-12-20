"""The pipeline: cut -> separate -> voice -> pitch -> maqam -> mix -> visemes (contract, section 5).

Converting the voice before the maqam step means one paid conversion per (excerpt, persona) serves
every maqam for free. Each stage is replaceable and is called through the contract's signature.
"""
from __future__ import annotations

import json
import logging
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np

from anyspeed_contracts import ELEVENLABS_ATTRIBUTION, Performance, Persona

from . import audio
from .config import Settings
from .errors import StudioError
from .mix import mix as mix_stage
from .provenance import StudioPerformance
from .separate import PassThroughSeparator, SeparationError, Separator
from .sources import SourceResolver
from .stages import Stage
from .voice import AUTO, VoiceService

log = logging.getLogger("studio.pipeline")

STAGE_NAMES = ("separate", "voice", "pitch", "maqam", "mix", "visemes")
PITCH_HOP_S = 0.01


@dataclass(frozen=True)
class PerformanceRequest:
    """A validated ``StudioPerformanceRequest``."""

    persona: Persona
    source: dict
    maqam_id: str | None = None
    start_s: float = 0.0
    duration_s: float | None = None
    provider: str = AUTO
    allow_live: bool = False
    allow_long: bool = False
    tonic_hz: float | None = None
    seed: int = 0


@dataclass
class Studio:
    """Everything a performance needs, built once per process."""

    settings: Settings
    sources: SourceResolver
    separator: Separator
    voice: VoiceService
    maqam: Stage
    visemes: Stage


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


_PASS_THROUGH = PassThroughSeparator()
NOT_SEPARATED = "The song was not separated into stems"
NO_SINGING = "Almost no singing was found in this excerpt"
SILENT_DBFS = -50.0                                # a "vocal" quieter than this (RMS) is treated as silence


def is_song(studio: Studio, source_kind: str) -> bool:
    """A library track is a full song. A recording is a clean vocal unless the server says uploads are songs;
    the built-in test tones are vocals by construction."""
    return source_kind == "library" or (source_kind == "recording" and studio.settings.separate_recordings)


def _energy(x: np.ndarray) -> float:
    return float(np.sum(np.asarray(x, dtype=np.float64) ** 2))


def vocal_share(stems: dict[str, np.ndarray], mix: np.ndarray) -> float:
    """The part of the excerpt's energy that sits in the vocal stem, 0..1."""
    total = _energy(mix)
    return _energy(stems["vocals"]) / total if total > 0 else 0.0


def prepare_vocal(studio: Studio, request: PerformanceRequest, warnings: list[str] | None = None, *, heavy: bool = True):
    """Cut the excerpt and get its stems. Returns (excerpt, stems, hold).

    ``hold`` is None when the vocal may be sent for a paid conversion, otherwise the reason it may
    not: the song could not be separated (its "vocal" is the whole mix), or there is next to
    nothing to convert. Credits are never spent on either. With ``heavy=False`` nothing is
    computed: a song's stems come from the cache or are None (estimates use this).
    """
    warnings = warnings if warnings is not None else []
    excerpt = studio.sources.cut(request.source, start_s=request.start_s, duration_s=request.duration_s, allow_long=request.allow_long)
    mix = excerpt.samples
    if not is_song(studio, excerpt.source.kind):
        stems = _PASS_THROUGH.separate(mix, audio.SR)
        return excerpt, stems, _silence_hold(stems, warnings)
    separator = studio.separator
    not_sent = "a song that could not be separated is not sent for conversion"
    if not separator.separates:
        warnings.append(f"{NOT_SEPARATED}: the whole mix was treated as the vocal.")
        return excerpt, _PASS_THROUGH.separate(mix, audio.SR), not_sent
    reason = separator.unavailable_reason()
    if reason is None:
        if not heavy:
            stems = separator.cached(mix, audio.SR)
            return excerpt, stems, (_singing_hold(studio, stems, mix, []) if stems is not None else None)
        try:
            stems = separator.separate(mix, audio.SR)
            if any(name not in stems for name in ("vocals", "drums", "bass", "other")):
                raise SeparationError("the separator did not return all four stems")
            return excerpt, stems, _singing_hold(studio, stems, mix, warnings)
        except SeparationError as exc:
            reason = str(exc)
    warnings.append(f"{NOT_SEPARATED} ({reason}); the whole mix was treated as the vocal.")
    return excerpt, _PASS_THROUGH.separate(mix, audio.SR), not_sent


def _silence_hold(stems: dict[str, np.ndarray], warnings: list[str]) -> str | None:
    vocal = stems["vocals"]
    rms = float(np.sqrt(_energy(vocal) / max(1, len(vocal))))
    if rms >= 10 ** (SILENT_DBFS / 20):
        return None
    warnings.append("The recording is almost silent.")
    return "the recording is almost silent"


def _singing_hold(studio: Studio, stems: dict[str, np.ndarray], mix: np.ndarray, warnings: list[str]) -> str | None:
    share = vocal_share(stems, mix)
    if share >= studio.settings.min_vocal_share:
        return _silence_hold(stems, warnings)
    warnings.append(f"{NO_SINGING}: the vocal stem holds {100 * share:.1f} % of its energy, so the persona has little to sing.")
    return "there is almost no singing in this excerpt"


def _drone(maqam, spec, tonic_hz: float, length: int, warnings: list[str]) -> np.ndarray | None:
    """The drone for a maqam whose backing is ``reduced`` (contract, section 4), or None with a warning."""
    make = getattr(maqam, "drone", None)
    if not callable(make):
        warnings.append("The maqam engine offers no drone, so the mix has none.")
        return None
    try:
        tone = np.asarray(make(tonic_hz, length / audio.SR, audio.SR, maqam=spec), dtype=np.float32).reshape(-1)
        if not len(tone) or not np.all(np.isfinite(tone)):
            raise ValueError("the drone is empty or not finite")
    except Exception as exc:                                   # noqa: BLE001 - a missing drone must not cost the performance
        log.warning("the drone could not be made: %s", type(exc).__name__)
        warnings.append("The drone could not be made, so the mix has none.")
        return None
    return audio.fit_length(tone, length)


def run_performance(studio: Studio, request: PerformanceRequest, performance_id: str,
                    progress: Callable[[str], None] = lambda stage: None) -> Performance:
    """Make one performance and write its folder. Returns the manifest.

    ``Performance.warnings`` says in plain words what was not done as asked: a live conversion that
    fell back to the local voice, a maqam that was not applied, a song that was not separated.
    """
    settings = studio.settings
    warnings: list[str] = []
    settings.work_dir.mkdir(parents=True, exist_ok=True)
    settings.performances_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"job-{performance_id[:8]}-", dir=settings.work_dir))
    try:
        progress("separate")
        excerpt, stems, hold = prepare_vocal(studio, request, warnings)
        vocal = np.ascontiguousarray(stems["vocals"], dtype=np.float32)
        vocal_path = work / "vocal.wav"
        audio.write_wav(vocal_path, vocal)

        progress("voice")
        # Credits are never spent on a whole mix (ElevenLabs converts a clean vocal) or on next to nothing.
        if hold is not None and request.provider == "elevenlabs":
            raise StudioError("provider_unavailable", f"Nothing was sent to ElevenLabs: {hold}.")
        outcome = studio.voice.convert(str(vocal_path), request.persona, seed=request.seed, provider=request.provider,
                                       allow_live=request.allow_live and hold is None)
        conversion = outcome.conversion
        if request.allow_live and conversion.provider != "elevenlabs":  # live was asked for and did not happen: say why
            if hold is not None:
                warnings.append(f"ElevenLabs was not used: {hold}. The {conversion.provider} voice was used instead.")
            elif outcome.fallback is not None:
                warnings.append(f"ElevenLabs was not used ({outcome.fallback.code}): {outcome.fallback.message} "
                                f"The {conversion.provider} voice was used instead.")
        converted = audio.load_vocal(conversion.audio_path)
        # only a remote conversion can come back late (codec delay); local results are sample-aligned already
        converted = audio.align_to(vocal, converted) if conversion.provider == "elevenlabs" else audio.fit_length(converted, len(vocal))

        progress("pitch")
        maqam = studio.maqam.impl
        pitch = maqam.extract_pitch(converted, audio.SR, hop_s=PITCH_HOP_S)

        progress("maqam")
        final_vocal = converted
        applied_maqam: str | None = None
        backing = "full"
        drone = None
        if request.maqam_id is not None:
            result = maqam.retune(converted, audio.SR, request.maqam_id, tonic_hz=request.tonic_hz, pitch=pitch)
            for warning in result.warnings:
                log.info("maqam: %s", warning)
                warnings.append(str(warning))
            if not studio.maqam.is_stand_in:
                final_vocal = audio.fit_length(np.asarray(result.audio, dtype=np.float32), len(converted))
                applied_maqam = request.maqam_id
                spec = next((m for m in maqam.list_maqamat() if m.id == request.maqam_id), None)
                backing = spec.backing if spec is not None else "full"
                pitch = maqam.extract_pitch(final_vocal, audio.SR, hop_s=PITCH_HOP_S)     # describe what is heard
                if backing == "reduced":
                    drone = _drone(maqam, spec, result.tonic_hz, len(final_vocal), warnings)
            # with the stand-in nothing was retuned, so the manifest names no maqam

        progress("mix")
        mixed = mix_stage(final_vocal, stems, audio.SR, backing=backing, drone=drone)

        progress("visemes")
        visemes, expression = studio.visemes.impl.analyse(final_vocal, audio.SR, pitch=pitch)

        if settings.output_format == "mp3":
            audio_name, audio_mime, original_name, write_audio = "audio.mp3", "audio/mpeg", "original.mp3", audio.write_mp3
        else:
            audio_name, audio_mime, original_name, write_audio = "audio.wav", "audio/wav", "original.wav", audio.write_wav
        write_audio(work / audio_name, mixed)
        # Contract 1.2: the excerpt as it was before anything touched it (the whole mix, same start and
        # length), so the page can play the original against the performance.
        original_url: str | None = original_name
        try:
            write_audio(work / original_name, audio.fit_length(excerpt.samples, len(mixed)))
        except Exception as exc:                                   # noqa: BLE001 - the comparison is an extra; the performance stands
            log.warning("the original excerpt could not be written: %s", type(exc).__name__)
            (work / original_name).unlink(missing_ok=True)
            original_url = None
            warnings.append("The original excerpt could not be saved, so there is nothing to compare this performance with.")
        _write_json(work / "visemes.json", visemes.to_dict())
        _write_json(work / "expression.json", expression.to_dict())
        _write_json(work / "pitch.json", pitch.to_dict())

        performance = StudioPerformance(
            id=performance_id, persona_id=request.persona.id, source=excerpt.source, audio_url=audio_name, audio_mime=audio_mime,
            duration_s=len(mixed) / audio.SR, visemes_url="visemes.json", expression_url="expression.json", pitch_url="pitch.json",
            origin=conversion.origin, provider=conversion.provider, maqam_id=applied_maqam,
            credits_estimated=conversion.credits_estimated, credits_charged=conversion.credits_charged,
            attribution=ELEVENLABS_ATTRIBUTION if conversion.provider == "elevenlabs" else None,
            created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            warnings=tuple(dict.fromkeys(w.strip() for w in warnings if w and w.strip())), original_url=original_url,
            provenance=outcome.provenance)
        (work / "performance.json").write_text(json.dumps(performance.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        folder = settings.performances_dir / performance_id
        (work / "vocal.wav").unlink(missing_ok=True)
        work.rename(folder)
        return performance
    finally:
        shutil.rmtree(work, ignore_errors=True)


def load_performance(settings: Settings, performance_id: str) -> Performance | None:
    """A finished performance from its folder, or None."""
    manifest = settings.performances_dir / performance_id / "performance.json"
    try:
        return StudioPerformance.from_dict(json.loads(manifest.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError):
        return None
