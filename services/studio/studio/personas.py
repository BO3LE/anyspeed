"""Personas as data: ``personas/<id>/persona.json`` plus the Studio's ``voice.json``.

Adding a persona means adding a folder. The store reads the folders each time it is asked, so a
new folder shows up without a restart and without a code change in the Studio. (The frozen contract
types accept the four agreed ids only; see "Contract change requests" in docs/STUDIO.md.)
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from anyspeed_contracts import PROVIDERS, ContractError, Persona

from .errors import StudioError

VOICE_SCHEMA = "anyspeed.persona.voice/1"
AVATAR_SCHEMA = "anyspeed.persona.avatar/1"

ELEVENLABS_MODES = ("speech", "singing")


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise ContractError(message)


def _number(value: Any, low: float, high: float, what: str) -> float:
    _need(isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high, f"{what} must be a number in {low}..{high}")
    return float(value)


@dataclass(frozen=True)
class PersonaVoice:
    """``personas/<id>/voice.json``: one entry per provider (shape in docs/STUDIO.md)."""

    persona_id: str
    providers: Mapping[str, Mapping[str, Any]]

    @classmethod
    def from_dict(cls, data: Any, persona_id: str) -> "PersonaVoice":
        _need(isinstance(data, dict), "voice.json: expected an object")
        _need(data.get("schema") == VOICE_SCHEMA, f"expected schema {VOICE_SCHEMA!r}, got {data.get('schema')!r}")
        _need(data.get("persona_id") == persona_id, f"voice.json is for {data.get('persona_id')!r}, the folder is {persona_id!r}")
        providers = data.get("providers")
        _need(isinstance(providers, dict) and providers, "voice.json: providers must be a non-empty object")
        for name, entry in providers.items():
            _need(name in PROVIDERS, f"voice.json: unknown provider {name!r}")
            _need(isinstance(entry, dict), f"voice.json: the {name} entry must be an object")
        eleven = providers.get("elevenlabs")
        if eleven is not None:
            voice_id = eleven.get("voice_id")
            _need(voice_id is None or (isinstance(voice_id, str) and voice_id.strip() != ""), "elevenlabs.voice_id is null or a voice id")
            # Omitting the model makes ElevenLabs fall back to a deprecated English model, so it is required here.
            _need(isinstance(eleven.get("model_id"), str) and eleven["model_id"].strip() != "", "elevenlabs.model_id must always be set")
            _need(eleven.get("voice_changer_mode") in ELEVENLABS_MODES, f"elevenlabs.voice_changer_mode is one of {ELEVENLABS_MODES}")
            _number(eleven.get("pitch_shift_semitones", 0), -24, 24, "elevenlabs.pitch_shift_semitones")
            _need(isinstance(eleven.get("remove_background_noise", False), bool), "elevenlabs.remove_background_noise is true or false")
        local = providers.get("local-dsp")
        if local is not None:
            _number(local.get("pitch_semitones", 0), -24, 24, "local-dsp.pitch_semitones")
            _number(local.get("formant_ratio", 1), 0.5, 2.0, "local-dsp.formant_ratio")
            _number(local.get("tilt_db_per_octave", 0), -6, 6, "local-dsp.tilt_db_per_octave")
        return cls(persona_id, providers)

    def entry(self, provider: str) -> Mapping[str, Any] | None:
        return self.providers.get(provider)


@dataclass(frozen=True)
class PersonaEntry:
    persona: Persona
    voice: PersonaVoice | None
    voice_problem: str | None          # why voice.json could not be used, when it could not
    avatar: dict | None                # Phase 4's avatar.json, passed through untouched
    folder: Path


@dataclass(frozen=True)
class SkippedFolder:
    folder: str
    reason: str


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class PersonaStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def scan(self) -> tuple[list[PersonaEntry], list[SkippedFolder]]:
        entries: list[PersonaEntry] = []
        skipped: list[SkippedFolder] = []
        if not self.root.is_dir():
            return entries, [SkippedFolder(str(self.root), "the personas folder does not exist")]
        for folder in sorted(p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith(".")):
            manifest = folder / "persona.json"
            if not manifest.is_file():
                skipped.append(SkippedFolder(folder.name, "no persona.json"))
                continue
            try:
                persona = Persona.from_dict(_read_json(manifest))
                _need(persona.id == folder.name, f"persona.json says {persona.id!r} but the folder is {folder.name!r}")
            except (ContractError, KeyError, TypeError, ValueError) as exc:
                skipped.append(SkippedFolder(folder.name, f"persona.json: {exc}"))
                continue
            voice, problem = None, None
            voice_file = folder / "voice.json"
            if voice_file.is_file():
                try:
                    voice = PersonaVoice.from_dict(_read_json(voice_file), persona.id)
                except (ContractError, KeyError, TypeError, ValueError) as exc:
                    problem = f"voice.json: {exc}"
            else:
                problem = "voice.json is missing"
            avatar = None
            avatar_file = folder / "avatar.json"
            if avatar_file.is_file():
                try:
                    candidate = _read_json(avatar_file)
                    if isinstance(candidate, dict) and candidate.get("schema") == AVATAR_SCHEMA:
                        avatar = candidate
                except ValueError:
                    avatar = None
            entries.append(PersonaEntry(persona, voice, problem, avatar, folder))
        entries.sort(key=lambda e: (e.persona.order, e.persona.id))
        return entries, skipped

    def list(self) -> list[PersonaEntry]:
        return self.scan()[0]

    def get(self, persona_id: str) -> PersonaEntry:
        for entry in self.list():
            if entry.persona.id == persona_id:
                return entry
        raise StudioError("unknown_persona", f"There is no persona {persona_id!r}.")

    def voice_entry(self, persona_id: str, provider: str) -> Mapping[str, Any] | None:
        """The provider's settings for a persona, or None when voice.json has none."""
        try:
            entry = self.get(persona_id)
        except StudioError:
            return None
        return entry.voice.entry(provider) if entry.voice is not None else None
