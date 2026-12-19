import json
import pathlib

import pytest

from anyspeed_contracts import (ELEVENLABS_ATTRIBUTION, MAQAM_IDS, PERSONA_IDS, ContractError, Conversion, ExpressionTrack, MaqamSpec,
                                Note, Performance, Persona, PitchTrack, Source, VisemeCue, VisemeTrack, VoiceProvider, cents)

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
    lambda: Persona("someone", "Someone", "pop", "any", 5),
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
