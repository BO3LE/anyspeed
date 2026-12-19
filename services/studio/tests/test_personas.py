"""Personas are data: a folder each."""
from __future__ import annotations

import json
import shutil

import pytest

from anyspeed_contracts import PERSONA_IDS, PROVIDERS

from studio.errors import StudioError
from studio.personas import VOICE_SCHEMA, PersonaStore

from .conftest import REPO_PERSONAS


def test_the_four_personas_load_with_their_voice_files():
    entries, skipped = PersonaStore(REPO_PERSONAS).scan()
    assert skipped == []
    assert [e.persona.id for e in entries] == list(PERSONA_IDS)          # in their agreed order
    for entry in entries:
        assert entry.voice is not None and entry.voice_problem is None
        assert set(entry.voice.providers) == set(PROVIDERS)              # one entry per provider
        eleven = entry.voice.entry("elevenlabs")
        assert eleven["voice_id"] is None                                # nothing is designed until the team's account exists
        assert eleven["model_id"] == "eleven_voice_changer_v2"
        assert eleven["voice_changer_mode"] == "singing"
        design = eleven["voice_design"]
        assert design["brief"] == entry.persona.voice_brief
        assert len(design["prompt"]) >= 100
        # a design call costs the characters of its preview text, which must be 100..1,000 long (roadmap 3.1)
        assert 100 <= len(design["preview_text"]) <= 1000
        local = entry.voice.entry("local-dsp")
        assert local["pitch_semitones"] == 0                             # anything else leaves the song's key
        assert 0.5 <= local["formant_ratio"] <= 2.0


def test_the_shipped_voice_files_carry_the_schema_tag():
    for persona_id in PERSONA_IDS:
        data = json.loads((REPO_PERSONAS / persona_id / "voice.json").read_text(encoding="utf-8"))
        assert data["schema"] == VOICE_SCHEMA and data["persona_id"] == persona_id


def test_adding_a_folder_adds_a_persona_without_a_restart(tmp_path):
    root = tmp_path / "personas"
    for persona_id in ("rashed", "layan"):
        shutil.copytree(REPO_PERSONAS / persona_id, root / persona_id)
    store = PersonaStore(root)
    assert [e.persona.id for e in store.list()] == ["rashed", "layan"]
    shutil.copytree(REPO_PERSONAS / "nova", root / "nova")               # no code change, no new store
    assert [e.persona.id for e in store.list()] == ["rashed", "layan", "nova"]
    assert store.get("nova").persona.name == "Nova"
    with pytest.raises(StudioError) as refused:
        store.get("zayn")
    assert refused.value.code == "unknown_persona"


def test_folders_that_do_not_follow_the_contract_are_skipped_with_a_reason(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS / "rashed", root / "rashed")
    shutil.copytree(REPO_PERSONAS / "layan", root / "mislabelled")       # folder name and id disagree
    (root / "empty").mkdir()
    unknown_schema = root / "zayn"
    unknown_schema.mkdir()
    (unknown_schema / "persona.json").write_text(json.dumps({"schema": "anyspeed.persona/2", "id": "zayn"}))
    outside = root / "fifth"                                             # an id the frozen contract does not list
    outside.mkdir()
    (outside / "persona.json").write_text(json.dumps({"schema": "anyspeed.persona/1", "id": "fifth", "name": "Fifth", "style": "x",
                                                      "voice_brief": "y", "order": 5, "fictional": True}))
    entries, skipped = PersonaStore(root).scan()
    assert [e.persona.id for e in entries] == ["rashed"]
    reasons = {s.folder: s.reason for s in skipped}
    assert set(reasons) == {"mislabelled", "empty", "zayn", "fifth"}
    assert "no persona.json" in reasons["empty"]
    assert "anyspeed.persona/2" in reasons["zayn"]
    assert "unknown persona id" in reasons["fifth"]


def test_a_persona_who_is_not_fictional_is_refused(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS / "rashed", root / "rashed")
    data = json.loads((root / "rashed" / "persona.json").read_text())
    data["fictional"] = False
    (root / "rashed" / "persona.json").write_text(json.dumps(data))
    entries, skipped = PersonaStore(root).scan()
    assert entries == [] and "fictional" in skipped[0].reason


@pytest.mark.parametrize("change, problem", [
    (lambda d: d.update(schema="anyspeed.persona.voice/2"), "schema"),
    (lambda d: d["providers"]["elevenlabs"].pop("model_id"), "model_id"),            # never fall back to the deprecated model
    (lambda d: d["providers"]["elevenlabs"].update(voice_changer_mode="opera"), "voice_changer_mode"),
    (lambda d: d["providers"]["elevenlabs"].update(pitch_shift_semitones=30), "pitch_shift_semitones"),
    (lambda d: d["providers"].update({"some-cloud": {}}), "unknown provider"),
    (lambda d: d["providers"]["local-dsp"].update(formant_ratio=5), "formant_ratio"),
    (lambda d: d.update(persona_id="nova"), "folder"),
])
def test_a_voice_file_with_a_mistake_is_not_used(tmp_path, change, problem):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS / "rashed", root / "rashed")
    path = root / "rashed" / "voice.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    entry = PersonaStore(root).get("rashed")
    assert entry.voice is None and problem in entry.voice_problem


def test_a_persona_without_a_voice_file_still_loads(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS / "rashed", root / "rashed")
    (root / "rashed" / "voice.json").unlink()
    store = PersonaStore(root)
    assert store.get("rashed").voice_problem == "voice.json is missing"
    assert store.voice_entry("rashed", "local-dsp") is None


def test_the_avatar_file_is_passed_through_untouched(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS / "rashed", root / "rashed")
    assert PersonaStore(root).get("rashed").avatar is None
    avatar = {"schema": "anyspeed.persona.avatar/1", "model": "/models/personas/rashed.glb", "anything": [1, 2]}
    (root / "rashed" / "avatar.json").write_text(json.dumps(avatar))
    assert PersonaStore(root).get("rashed").avatar == avatar
