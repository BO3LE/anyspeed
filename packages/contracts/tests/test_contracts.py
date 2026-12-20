import json
import pathlib

import pytest

from anyspeed_contracts import (CONTRACT_VERSION, ELEVENLABS_ATTRIBUTION, MAQAM_IDS, PERSONA_ID_PATTERN, PERSONA_IDS, STUDIO_ERROR_CODES,
                                ContractError, Conversion, ExpressionTrack, MaqamSpec, Note, Performance, Persona, PitchTrack, Source,
                                TONIC_NOTES, VisemeCue, VisemeTrack, VoiceProvider, cents, is_persona_id, tonic_note_hz)

ROOT = pathlib.Path(__file__).resolve().parents[3]


def test_the_four_persona_files_follow_the_contract():
    seen = []
    for pid in PERSONA_IDS:
        data = json.loads((ROOT / "personas" / pid / "persona.json").read_text())
        persona = Persona.from_dict(data)
        assert persona.id == pid and persona.to_dict() == data
        seen.append(persona.order)
    assert sorted(seen) == [1, 2, 3, 4]


def test_round_trips():
    pitch = PitchTrack(0.01, (0.0, 220.0, 221.5), (0.0, 0.4, 0.5))
    assert PitchTrack.from_dict(json.loads(json.dumps(pitch.to_dict()))) == pitch and pitch.duration_s == pytest.approx(0.03)
    visemes = VisemeTrack(1.0, (VisemeCue(0.0, "sil"), VisemeCue(0.2, "aa", 0.8), VisemeCue(0.7, "sil", 1.0)))
    assert VisemeTrack.from_dict(json.loads(json.dumps(visemes.to_dict()))) == visemes
    expression = ExpressionTrack(0.05, (0.0, 0.5), (None, 0.25), (0.05,))
    assert ExpressionTrack.from_dict(json.loads(json.dumps(expression.to_dict()))) == expression
    rast = MaqamSpec("rast", "Rast", (0, 200, 350, 500, 700, 900, 1050), "reduced")
    assert MaqamSpec.from_dict(json.loads(json.dumps(rast.to_dict()))) == rast
    note = Note(0.5, 0.9, 246.94, 200.0, 1)
    assert Note.from_dict(note.to_dict()) == note
    perf = Performance(id="perf_0123456789ab", persona_id="nova", maqam_id="hijaz", source=Source("sample", "Test vocal", "CC0-1.0"),
                       audio_url="audio.wav", audio_mime="audio/wav", duration_s=15.0, visemes_url="visemes.json", origin="mock", provider="mock",
                       created_at="2026-12-19T00:00:00Z")
    assert Performance.from_dict(json.loads(json.dumps(perf.to_dict()))) == perf


def test_ids_and_cents():
    assert len(MAQAM_IDS) == 5 and len(PERSONA_IDS) == 4
    assert cents(440.0, 220.0) == pytest.approx(1200.0)


@pytest.mark.parametrize("make", [
    lambda: PitchTrack(0.0, (220.0,)),
    lambda: PitchTrack(0.01, (220.0,), (0.1, 0.2)),
    lambda: Note(1.0, 1.0, 220.0),
    lambda: MaqamSpec("rast", "Rast", (0, 350, 200, 500, 700), "reduced"),
    lambda: MaqamSpec("kurd", "Kurd", (0, 100, 300, 500, 700, 800, 1000), "full"),
    lambda: VisemeTrack(1.0, (VisemeCue(0.1, "aa"),)),
    lambda: VisemeCue(0.0, "viseme_aa"),
    lambda: ExpressionTrack(0.05, (0.5,), (None, None)),
    lambda: Source("library", "A song", "CC BY 4.0"),
    lambda: Persona("Some One", "Someone", "pop", "any", 5),
    lambda: Persona("../rashed", "Someone", "pop", "any", 5),
    lambda: Persona("rashed", "Rashed", "khaleeji", "deep, warm male", 1, fictional=False),
])
def test_values_outside_the_contract_are_refused(make):
    with pytest.raises(ContractError):
        make()


def test_origin_labels_cannot_lie():
    ok = dict(audio_path="a.mp3", seconds=15.0, cache_key="k")
    Conversion(provider="elevenlabs", origin="cached", **ok)
    Conversion(provider="local-dsp", origin="local", **ok)
    Conversion(provider="mock", origin="mock", **ok)
    for provider, origin in (("mock", "live"), ("local-dsp", "cached"), ("elevenlabs", "local"), ("mock", "local")):
        with pytest.raises(ContractError):
            Conversion(provider=provider, origin=origin, **ok)
    base = dict(id="perf_x", persona_id="rashed", source=Source("recording", "Take 1", "own recording"), audio_url="a.mp3", duration_s=15.0,
                visemes_url="v.json", created_at="2026-12-19T00:00:00Z")
    with pytest.raises(ContractError):                       # ElevenLabs output without its attribution
        Performance(origin="live", provider="elevenlabs", **base)
    Performance(origin="live", provider="elevenlabs", attribution=ELEVENLABS_ATTRIBUTION, **base)


def test_a_provider_is_recognised_by_its_shape():
    class Fake:
        name = "mock"

        def available(self):
            return True

        def estimate_credits(self, seconds):
            return 0

        def convert(self, vocal_path, persona, *, seed):
            return Conversion(audio_path=vocal_path, provider="mock", origin="mock", seconds=1.0, cache_key="k", seed=seed)

    assert isinstance(Fake(), VoiceProvider)


# ---------------------------------------------------------------- contract 1.1: additions only

PERF = dict(id="perf_0123456789ab", source=Source("sample", "Test vocal", "CC0-1.0"), audio_url="audio.wav", audio_mime="audio/wav",
            duration_s=15.0, visemes_url="visemes.json", origin="mock", provider="mock", created_at="2026-12-19T00:00:00Z")


def test_a_new_persona_is_a_new_folder_not_a_new_release():
    assert CONTRACT_VERSION == "1.3" and PERSONA_IDS == ("rashed", "layan", "zayn", "nova")      # the built-in four are unchanged
    fifth = Persona("mariam", "Mariam", "indie folk", "soft, breathy female", 5)
    assert Persona.from_dict(json.loads(json.dumps(fifth.to_dict()))) == fifth
    assert Performance(persona_id="mariam", **PERF).persona_id == "mariam"
    for good in (*PERSONA_IDS, "mariam", "dj-noor", "singer2", "ab"):
        assert is_persona_id(good)
    for bad in ("", "a", "Rashed", "rashed ", "2pac", "-noor", "noor_1", "../nova", "nova/..", "n" * 33, None, 7):
        assert not is_persona_id(bad)
        if isinstance(bad, str):
            with pytest.raises(ContractError):
                Performance(persona_id=bad, **PERF)
    assert PERSONA_ID_PATTERN == r"[a-z][a-z0-9-]{1,31}"          # the same pattern as in contract.ts


def test_warnings_are_optional_and_left_out_when_empty():
    quiet = Performance(persona_id="nova", **PERF)
    assert quiet.warnings == () and "warnings" not in quiet.to_dict()             # a 1.0 reader sees exactly what it saw before
    old_manifest = quiet.to_dict()
    assert Performance.from_dict(old_manifest) == quiet                           # and a 1.0 manifest still loads
    noted = Performance(persona_id="nova", warnings=("The maqam step was skipped: the engine is not installed.",), **PERF)
    data = json.loads(json.dumps(noted.to_dict()))
    assert data["warnings"] == ["The maqam step was skipped: the engine is not installed."]
    assert Performance.from_dict(data) == noted
    for bad in (("",), (3,), ["a list, not a tuple"]):
        with pytest.raises(ContractError):
            Performance(persona_id="nova", warnings=bad, **PERF)


def test_the_error_codes_of_the_studio_service():
    assert len(STUDIO_ERROR_CODES) == len(set(STUDIO_ERROR_CODES)) == 12
    assert "internal_error" in STUDIO_ERROR_CODES and STUDIO_ERROR_CODES[:11] == (
        "bad_request", "not_found", "unknown_persona", "unknown_maqam", "too_long", "license_forbids_changes", "live_disabled",
        "budget_exceeded", "provider_unavailable", "copyrighted_material", "upload_too_large")       # the 1.0 list, in its order


# ---------------------------------------------------------------- contract 1.2: additions only

def test_the_original_excerpt_is_optional_and_older_manifests_still_load():
    without = Performance(persona_id="nova", **PERF)
    assert without.original_url is None and without.to_dict()["original_url"] is None
    older = {key: value for key, value in without.to_dict().items() if key != "original_url"}      # as written for 1.0 and 1.1
    assert Performance.from_dict(older) == without
    compared = Performance(persona_id="nova", original_url="original.wav", **PERF)
    data = json.loads(json.dumps(compared.to_dict()))
    assert data["original_url"] == "original.wav" and Performance.from_dict(data) == compared
    assert {key: value for key, value in data.items() if key != "original_url"} == older           # nothing else changed
    for bad in ("", 3, ["original.wav"]):
        with pytest.raises(ContractError):
            Performance(persona_id="nova", original_url=bad, **PERF)


# ---------------------------------------------------------------- contract 1.3: additions only

def test_a_tonic_can_be_named_as_a_note():
    assert TONIC_NOTES == ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
    assert tonic_note_hz("A", 4) == 440.0
    assert abs(tonic_note_hz("C", 4) - 261.6256) < 1e-3
    assert abs(tonic_note_hz("D") - 146.8324) < 1e-3                     # octave 3 by default
    for sharp, flat in (("C#", "Db"), ("F#", "Gb"), ("A#", "Bb"), ("D#", "Eb"), ("G#", "Ab")):
        assert abs(tonic_note_hz(sharp) - tonic_note_hz(flat)) < 1e-9
    assert tonic_note_hz("eb") == tonic_note_hz("E♭") == tonic_note_hz(" Eb ")
    steps = [round(cents(tonic_note_hz(n), tonic_note_hz("C")), 6) for n in TONIC_NOTES]
    assert steps == [100.0 * k for k in range(12)]
    for bad in ("", "H", "Cb#", "do", "E half-flat", "C4", None, 3):
        with pytest.raises(ContractError):
            tonic_note_hz(bad)
