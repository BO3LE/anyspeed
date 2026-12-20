"""Personas are data: a folder each."""
from __future__ import annotations

import json
import shutil
import unicodedata

import pytest

from anyspeed_contracts import PERSONA_IDS, PROVIDERS, ContractError

from studio.__main__ import main as cli
from studio.errors import StudioError
from studio.personas import VOICE_SCHEMA, PersonaStore, create_persona, describe, design_check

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
        assert 20 <= len(design["prompt"]) <= 1000                       # what the voice-design form takes
        # A design call costs the characters of its preview text, which must be 100..1,000 long. The plan
        # (roadmap 5.5) counts 100 per attempt, so each text is exactly the minimum, with no diacritics
        # whose counting could be argued about.
        assert len(design["preview_text"]) == 100 and design["preview_text"] == design["preview_text"].strip()
        assert not any(unicodedata.combining(ch) for ch in design["preview_text"])
        assert design_check(design) == (100, [])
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
    outside = root / "Not_A_Slug"                                        # an id that is not a lower-case slug
    outside.mkdir()
    (outside / "persona.json").write_text(json.dumps({"schema": "anyspeed.persona/1", "id": "Not_A_Slug", "name": "Fifth", "style": "x",
                                                      "voice_brief": "y", "order": 5, "fictional": True}))
    entries, skipped = PersonaStore(root).scan()
    assert [e.persona.id for e in entries] == ["rashed"]
    reasons = {s.folder: s.reason for s in skipped}
    assert set(reasons) == {"mislabelled", "empty", "zayn", "Not_A_Slug"}
    assert "no persona.json" in reasons["empty"]
    assert "anyspeed.persona/2" in reasons["zayn"]
    assert "not a persona id" in reasons["Not_A_Slug"]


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
    shipped = json.loads((root / "rashed" / "avatar.json").read_text())
    assert PersonaStore(root).get("rashed").avatar == shipped              # the file Phase 4 ships, as it is
    (root / "rashed" / "avatar.json").unlink()
    assert PersonaStore(root).get("rashed").avatar is None                 # a persona without one is still a persona
    avatar = {"schema": "anyspeed.persona.avatar/1", "model": "/models/personas/rashed.glb", "anything": [1, 2]}
    (root / "rashed" / "avatar.json").write_text(json.dumps(avatar))
    assert PersonaStore(root).get("rashed").avatar == avatar


# ---------------------------------------------------------------- the registry is open: a new character is a new folder

def test_a_fifth_persona_is_a_folder_and_nothing_else(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS, root)
    folder = create_persona(root, "mariam", name="Mariam", style="indie folk", voice_brief="soft, breathy female", formant_ratio=1.06)
    assert sorted(p.name for p in folder.iterdir()) == ["persona.json", "voice.json"]
    store = PersonaStore(root)
    assert [e.persona.id for e in store.list()] == ["rashed", "layan", "zayn", "nova", "mariam"]       # order 5: after the built-in four
    entry = store.get("mariam")
    assert (entry.persona.name, entry.persona.order, entry.persona.fictional, entry.voice_problem) == ("Mariam", 5, True, None)
    assert entry.voice.entry("elevenlabs")["voice_id"] is None and entry.voice.entry("elevenlabs")["model_id"] == "eleven_voice_changer_v2"
    assert entry.voice.entry("elevenlabs")["voice_changer_mode"] == "singing"
    assert entry.voice.entry("local-dsp") == {"pitch_semitones": 0, "formant_ratio": 1.06, "tilt_db_per_octave": 0.0}
    assert "real singer" in entry.voice.entry("elevenlabs")["voice_design"]["notes"]


def test_what_cannot_become_a_persona(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS / "rashed", root / "rashed")
    ok = dict(name="X", style="pop", voice_brief="bright")
    for bad_id in ("Mariam", "m", "../escape", "a b", "rashed/x", "9lives", ""):
        with pytest.raises(ContractError):
            create_persona(root, bad_id, **ok)
    with pytest.raises(ContractError, match="already exists"):
        create_persona(root, "rashed", **ok)
    for missing in ("name", "style", "voice_brief"):
        with pytest.raises(ContractError):
            create_persona(root, "mariam", **{**ok, missing: "  "})
    with pytest.raises(ContractError):
        create_persona(root, "mariam", formant_ratio=9.0, **ok)                 # outside what voice.json allows
    assert sorted(p.name for p in root.iterdir()) == ["rashed"]                # nothing half-written is left behind


def test_the_report_says_what_each_persona_still_needs(tmp_path):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS, root)
    create_persona(root, "mariam", name="Mariam", style="indie folk", voice_brief="soft, breathy female", order=2)
    (root / "empty").mkdir()
    report = describe(root)
    by_id = {p["id"]: p for p in report["personas"]}
    assert set(by_id) == {"rashed", "layan", "zayn", "nova", "mariam"}
    assert by_id["rashed"]["voice_json"] and by_id["rashed"]["local_dsp"] and not by_id["rashed"]["elevenlabs_voice"]
    assert "no ElevenLabs voice yet (voice_id is null)" in by_id["rashed"]["todo"]
    assert "no avatar.json" not in by_id["rashed"]["todo"] and "no avatar.json" in by_id["mariam"]["todo"]
    assert "no voice-design prompt written" in by_id["mariam"]["todo"] and "no voice-design prompt written" not in by_id["rashed"]["todo"]
    assert "no voice-design preview text written" in by_id["mariam"]["todo"]
    assert (by_id["rashed"]["design_attempt_credits"], by_id["mariam"]["design_attempt_credits"]) == (100, 0)
    assert report["skipped"] == [{"folder": "empty", "reason": "no persona.json"}]
    assert report["notes"] == ["order 2 is used by more than one persona"]


def test_the_voice_design_fields_are_checked_against_what_elevenlabs_takes():
    good = {"prompt": "A warm, low voice for slow songs.", "preview_text": "a" * 100}
    assert design_check(good) == (100, [])
    assert design_check({**good, "preview_text": "a" * 99})[1] == ["the preview text has 99 characters; ElevenLabs takes 100 to 1000"]
    assert design_check({**good, "preview_text": "a" * 1001})[1] == ["the preview text has 1001 characters; ElevenLabs takes 100 to 1000"]
    cost, over = design_check({**good, "preview_text": "a" * 113})
    assert cost == 113 and "would cost 113 credits, the plan counts 100" in over[0]
    assert design_check({**good, "prompt": "too short"})[1] == ["the voice-design prompt has 9 characters; ElevenLabs takes 20 to 1000"]
    marked = "\u0645\u064e" * 50                                           # fifty letters, each with a vowel mark
    assert any("50 combining marks" in problem for problem in design_check({**good, "preview_text": marked})[1])
    assert any("space" in problem for problem in design_check({**good, "preview_text": "a" * 99 + " "})[1])
    assert design_check({}) == (0, ["no voice-design prompt written", "no voice-design preview text written"])


def test_the_personas_command(tmp_path, monkeypatch, capsys):
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS, root)
    monkeypatch.setenv("STUDIO_PERSONAS_DIR", str(root))
    assert cli(["personas", "new", "mariam", "--name", "Mariam", "--style", "indie folk", "--voice-brief", "soft, breathy female"]) == 0
    assert "fictional" in capsys.readouterr().out
    assert cli(["personas"]) == 0
    listing = capsys.readouterr().out
    assert "mariam" in listing and "to do: no ElevenLabs voice yet" in listing
    assert cli(["personas", "new", "mariam", "--name", "Mariam", "--style", "x", "--voice-brief", "y"]) == 2      # already there
    assert "already exists" in capsys.readouterr().err
    assert cli(["personas", "--json"]) == 0
    assert [p["id"] for p in json.loads(capsys.readouterr().out)["personas"]][-1] == "mariam"
    (root / "broken").mkdir()
    assert cli(["personas"]) == 1                                              # a skipped folder is worth a non-zero exit
