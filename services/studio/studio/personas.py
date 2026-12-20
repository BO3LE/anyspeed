"""The persona registry: every folder ``personas/<id>/`` is a character.

A persona is data, not code: ``persona.json`` (who they are), the Studio's ``voice.json`` (how each
provider makes their voice) and, once Phase 4 has made one, ``avatar.json``. The registry reads the
folders each time it is asked, so a new folder shows up without a restart and without a code
change. Since contract 1.1 a persona id is any lower-case slug, so the built-in four are only the
ones that ship.

``create_persona`` writes the two files for a new character; ``describe`` reports the state of
every folder (``python -m studio personas`` prints it).
"""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from anyspeed_contracts import PROVIDERS, ContractError, Persona, is_persona_id

from .errors import StudioError

VOICE_SCHEMA = "anyspeed.persona.voice/1"
AVATAR_SCHEMA = "anyspeed.persona.avatar/1"

ELEVENLABS_MODES = ("speech", "singing")
ELEVENLABS_MODEL = "eleven_voice_changer_v2"
ORIGINAL_VOICE_NOTE = ("An original, fictional voice. Do not base it on, name, or steer it towards any real singer or speaker. "
                       "A designed voice can sound different when it sings than in its spoken preview, so judge it on a converted excerpt.")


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


# Kept for the code that imported the old name; the store is the registry.
PersonaRegistry = PersonaStore

# ElevenLabs Voice Design, from its public documentation: the voice description is 20 to 1000
# characters, the preview text 100 to 1000, and one generation costs the preview text's characters.
# The roadmap (section 5.5) plans 100 characters per attempt, the smallest the service takes.
DESIGN_PROMPT_CHARS = (20, 1000)
DESIGN_TEXT_CHARS = (100, 1000)
DESIGN_PLANNED_CHARS = 100


def design_check(design: Mapping[str, Any]) -> tuple[int, list[str]]:
    """(credits one design attempt costs, what is wrong with the voice-design fields)."""
    prompt, text = str(design.get("prompt") or "").strip(), str(design.get("preview_text") or "")
    problems: list[str] = []
    if not prompt:
        problems.append("no voice-design prompt written")
    elif not DESIGN_PROMPT_CHARS[0] <= len(prompt) <= DESIGN_PROMPT_CHARS[1]:
        problems.append(f"the voice-design prompt has {len(prompt)} characters; ElevenLabs takes {DESIGN_PROMPT_CHARS[0]} to {DESIGN_PROMPT_CHARS[1]}")
    if not text:
        problems.append("no voice-design preview text written")
    else:
        if not DESIGN_TEXT_CHARS[0] <= len(text) <= DESIGN_TEXT_CHARS[1]:
            problems.append(f"the preview text has {len(text)} characters; ElevenLabs takes {DESIGN_TEXT_CHARS[0]} to {DESIGN_TEXT_CHARS[1]}")
        elif len(text) > DESIGN_PLANNED_CHARS:
            problems.append(f"the preview text has {len(text)} characters: a design attempt would cost {len(text)} credits, "
                            f"the plan counts {DESIGN_PLANNED_CHARS}")
        if text != text.strip():
            problems.append("the preview text starts or ends with a space, which may not be counted")
        marks = sum(1 for ch in text if unicodedata.combining(ch))
        if marks:
            problems.append(f"the preview text has {marks} combining marks (diacritics); how ElevenLabs counts them is not documented")
    return len(text), problems


# ---------------------------------------------------------------- adding and checking personas

def voice_template(persona: Persona, *, formant_ratio: float = 1.0, tilt_db_per_octave: float = 0.0, tremolo_hz: float = 5.0,
                   preview_language: str = "en") -> dict:
    """A ``voice.json`` for a new persona: no ElevenLabs voice yet, and a neutral local timbre to tune."""
    return {
        "schema": VOICE_SCHEMA,
        "persona_id": persona.id,
        "providers": {
            "elevenlabs": {
                "voice_id": None,
                "model_id": ELEVENLABS_MODEL,
                "voice_changer_mode": "singing",
                "pitch_shift_semitones": 0,
                "remove_background_noise": False,
                "voice_design": {"status": "not designed", "brief": persona.voice_brief, "prompt": "", "preview_text": "",
                                 "preview_language": preview_language, "notes": ORIGINAL_VOICE_NOTE},
            },
            "local-dsp": {"pitch_semitones": 0, "formant_ratio": formant_ratio, "tilt_db_per_octave": tilt_db_per_octave},
            "seed-vc": {"reference_audio": None},
            "mock": {"tremolo_hz": tremolo_hz},
        },
    }


def create_persona(root: Path, persona_id: str, *, name: str, style: str, voice_brief: str, order: int | None = None,
                   formant_ratio: float = 1.0, tilt_db_per_octave: float = 0.0, preview_language: str = "en") -> Path:
    """Write ``<root>/<id>/persona.json`` and ``voice.json`` for a new, fictional character.

    Refuses an id that is not a slug, a folder that already exists and empty fields. Nothing else
    has to change for the Studio to list the persona and sing as them with the local providers.
    """
    root = Path(root)
    if not is_persona_id(persona_id):
        raise ContractError(f"not a persona id: {persona_id!r} (2 to 32 of a-z, 0-9 and '-', starting with a letter)")
    for label, value in (("name", name), ("style", style), ("voice brief", voice_brief)):
        if not isinstance(value, str) or not value.strip():
            raise ContractError(f"a persona needs a {label}")
    folder = root / persona_id
    if folder.exists():
        raise ContractError(f"{folder} already exists")
    existing, _ = PersonaStore(root).scan()
    if order is None:
        order = max((entry.persona.order for entry in existing), default=0) + 1
    persona = Persona(persona_id, name.strip(), style.strip(), voice_brief.strip(), int(order))
    voice = voice_template(persona, formant_ratio=formant_ratio, tilt_db_per_octave=tilt_db_per_octave, preview_language=preview_language)
    PersonaVoice.from_dict(voice, persona.id)                  # the template must pass the same check as a hand-written file
    folder.mkdir(parents=True)
    for file_name, data in (("persona.json", persona.to_dict()), ("voice.json", voice)):
        (folder / file_name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return folder


def describe(root: Path) -> dict:
    """The state of every folder under ``root``: what is ready, what is missing, what was skipped and why."""
    entries, skipped = PersonaStore(root).scan()
    personas = []
    for entry in entries:
        eleven = entry.voice.entry("elevenlabs") if entry.voice is not None else None
        design = (eleven or {}).get("voice_design") or {}
        todo = []
        if entry.voice is None:
            todo.append(entry.voice_problem or "voice.json is missing")
        else:
            if eleven is None:
                todo.append("no elevenlabs entry in voice.json")
            elif not eleven.get("voice_id"):
                todo.append("no ElevenLabs voice yet (voice_id is null)")
            if eleven is not None and not eleven.get("voice_id"):          # the design fields matter until a voice exists
                todo.extend(design_check(design)[1])
            if entry.voice.entry("local-dsp") is None:
                todo.append("no local-dsp entry in voice.json")
        if entry.avatar is None:
            todo.append("no avatar.json")
        personas.append({
            "id": entry.persona.id, "name": entry.persona.name, "order": entry.persona.order, "style": entry.persona.style,
            "voice_json": entry.voice is not None, "elevenlabs_voice": bool(eleven and eleven.get("voice_id")),
            "local_dsp": entry.voice is not None and entry.voice.entry("local-dsp") is not None,
            "avatar": entry.avatar is not None, "preview_text_chars": len(str(design.get("preview_text") or "")),
            "design_attempt_credits": design_check(design)[0] if eleven is not None else None, "todo": todo,
        })
    orders = [p["order"] for p in personas]
    notes = [f"order {value} is used by more than one persona" for value in sorted({o for o in orders if orders.count(o) > 1})]
    return {"root": str(root), "personas": personas, "skipped": [{"folder": s.folder, "reason": s.reason} for s in skipped], "notes": notes}
