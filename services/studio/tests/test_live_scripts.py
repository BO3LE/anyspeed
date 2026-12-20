"""The two scripts that spend credits on purpose (voice design, the first 15-second conversion), and
the provenance a performance carries. All against the fake server on 127.0.0.1."""
from __future__ import annotations

import io
import json

import pytest
import soundfile as sf

from studio import audio, trial, voice_design
from studio.ledger import Ledger
from studio.provenance import LABELS, StudioPerformance, label_for
from studio.sources import SourceResolver

from .conftest import as_real, live


def run(module, argv, settings, **kw):
    buffer = io.StringIO()
    code = module.main(argv, settings=settings, stdout=buffer, ask=None, **kw)
    return code, buffer.getvalue()


def posts(fake):
    return [r for r in fake.requests if r[0] == "POST"]


def unset_voice(settings, persona_id="rashed"):
    path = settings.personas_dir / persona_id / "voice.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["providers"]["elevenlabs"]["voice_id"] = None
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def ledger_of(settings):
    return Ledger(settings.ledger_path, month_cap=settings.month_cap, live_reserve=settings.live_reserve)


# ---------------------------------------------------------------- voice design

def test_design_dry_run_without_a_key_sends_nothing(settings, fake):
    unset_voice(settings)
    code, out = run(voice_design, ["design"], settings)
    assert code == 0 and "100 credits" in out and "Dry run: nothing was sent" in out
    assert fake.requests == []


def test_design_dry_run_reads_the_balance_and_spends_nothing(settings, fake):
    unset_voice(settings)
    code, out = run(voice_design, ["design", "--persona", "rashed"], live(settings, fake))
    assert code == 0 and "8800 of 10000 credits left" in out and "voice slots 0/3" in out
    assert "Dry run: nothing was spent" in out
    assert posts(fake) == [] and fake.character_count == 1200
    assert ledger_of(settings).calls() == []


def test_design_refuses_a_persona_that_already_has_a_voice(settings, fake):
    code, out = run(voice_design, ["design", "--yes"], live(settings, fake))
    assert code == 2 and "--again" in out and fake.requests == []


def test_design_refuses_a_paid_plan_before_sending(settings, fake):
    unset_voice(settings)
    fake.subscription_response = {"tier": "creator"}
    code, out = run(voice_design, ["design", "--yes"], live(settings, fake))
    assert code == 1 and "not 'free'" in out and posts(fake) == []


def test_design_then_save_writes_the_voice_id(settings, fake):
    voice_json = unset_voice(settings)
    s = live(settings, fake)
    code, out = run(voice_design, ["design", "--yes", "--seed", "7"], s)
    assert code == 0, out
    [call] = posts(fake)
    assert call[1] == "/v1/text-to-voice/design" and call[2] == {"output_format": "mp3_44100_128"}
    body = call[3]
    assert body["model_id"] == "eleven_multilingual_ttv_v2" and body["seed"] == 7 and len(body["text"]) == 100
    assert "tarab" in body["voice_description"]
    folder = next((settings.data_dir / "voice-design" / "rashed").iterdir())
    record = json.loads((folder / "design.json").read_text(encoding="utf-8"))
    assert record["credits_charged"] == 100 and record["character_cost"] == 100 and record["request_id"].startswith("req_fake_")
    assert record["simulated"] is True and record["provider"] == "mock"
    assert sorted(p.name for p in folder.glob("preview-*.mp3")) == ["preview-1.mp3", "preview-2.mp3", "preview-3.mp3"]
    [row] = ledger_of(settings).calls()
    assert row["purpose"] == "voice-design" and row["status"] == "ok" and row["credits_charged"] == 100 and row["account"] == "simulated"

    code, out = run(voice_design, ["save", "--preview", "2"], s)                 # dry run
    assert code == 0 and "nothing was saved" in out and len(posts(fake)) == 1
    code, out = run(voice_design, ["save", "--preview", "2", "--yes"], s)
    assert code == 0, out
    saved = posts(fake)[-1]
    assert saved[1] == "/v1/text-to-voice" and saved[3]["generated_voice_id"] == "gen-1-2"
    assert saved[3]["played_not_selected_voice_ids"] == ["gen-1-1", "gen-1-3"]
    data = json.loads(voice_json.read_text(encoding="utf-8"))["providers"]["elevenlabs"]
    assert data["voice_id"] == "voice-designed-1" and data["voice_design"]["status"].startswith("designed ")
    assert data["model_id"] == "eleven_voice_changer_v2" and data["voice_changer_mode"] == "singing"     # untouched
    code, out = run(voice_design, ["save", "--preview", "1", "--yes"], s)
    assert code == 2 and "already saved" in out


def test_save_refuses_when_every_slot_is_used(settings, fake):
    unset_voice(settings)
    s = live(settings, fake)
    assert run(voice_design, ["design", "--yes"], s)[0] == 0
    fake.voice_slots_used = 3
    code, out = run(voice_design, ["save", "--preview", "1", "--yes"], s)
    assert code == 1 and "slot" in out and posts(fake)[-1][1] == "/v1/text-to-voice/design"


def test_a_failed_design_is_recorded_and_not_repeated(settings, fake):
    unset_voice(settings)
    fake.design_response = (402, {"detail": {"status": "paid_plan_required", "message": "no"}})
    code, out = run(voice_design, ["design", "--yes"], live(settings, fake))
    assert code == 1 and "HTTP 402" in out and len(posts(fake)) == 1
    [row] = ledger_of(settings).calls()
    assert row["status"] == "failed" and row["credits_charged"] == 0


# ---------------------------------------------------------------- the 15-second conversion

@pytest.fixture
def recording(settings, sample):
    """The built-in tone handed over as an upload: a clean vocal, so it may be sent."""
    data = io.BytesIO()
    sf.write(data, sample[: 3 * audio.SR], audio.SR, format="WAV", subtype="PCM_16")
    return SourceResolver(settings).uploads.add(data.getvalue(), license_text="Our own recording", filename="take.wav")["upload_id"]


def test_pick_track_prefers_a_sung_cc0_track():
    tracks = [
        {"id": "a", "license": "CC BY-NC 3.0", "license_url": None, "singing": {"start_s": 1, "sung": 1.0, "share": 0.99}},
        {"id": "b", "license": "CC0 1.0 Universal", "license_url": None, "singing": {"start_s": 5, "sung": 1.0, "share": 0.9}},
        {"id": "c", "license": "CC0 1.0 Universal", "license_url": None, "singing": {"start_s": 0, "sung": 0.5, "share": 0.99}},
        {"id": "d", "license": "CC0", "license_url": None, "singing": None},
    ]
    assert trial.pick_track(tracks)["id"] == "b"
    assert trial.pick_track(tracks[:1])["id"] == "a"
    assert trial.pick_track(tracks[2:]) is None


def test_trial_dry_run_without_a_key(settings, fake, recording):
    code, out = run(trial, ["--upload-id", recording], settings)
    assert code == 0 and "estimate      60 credits" in out and "Dry run: nothing was sent" in out
    assert fake.requests == []


def test_trial_dry_run_with_a_key_spends_nothing(settings, fake, recording):
    code, out = run(trial, ["--upload-id", recording], live(settings, fake))
    assert code == 0 and "Dry run: nothing was spent" in out and "local test server" in out
    assert posts(fake) == []


def test_trial_refuses_an_unseparated_song(settings, fake):
    code, out = run(trial, [], live(settings, fake))
    assert code in (1, 2) and posts(fake) == []


def test_trial_needs_a_voice(settings, fake, recording):
    unset_voice(settings)
    code, out = run(trial, ["--upload-id", recording, "--yes"], live(settings, fake))
    assert code == 1 and "designed voice" in out and posts(fake) == []


def test_trial_against_the_test_server_is_labelled_mock(settings, fake, recording):
    code, out = run(trial, ["--upload-id", recording, "--yes"], live(settings, fake))
    assert code == 0, out
    folder = next(settings.performances_dir.iterdir())
    manifest = json.loads((folder / "performance.json").read_text(encoding="utf-8"))
    assert manifest["origin"] == "mock" and manifest["provenance"]["label"] == "mock" and manifest["provenance"]["simulated"] is True


def test_trial_live_then_cached_provenance(settings, fake, recording):
    s = live(settings, fake)
    code, out = run(trial, ["--upload-id", recording, "--yes"], s, provider_factory=as_real)
    assert code == 0, out
    assert len([p for p in posts(fake) if p[1].startswith("/v1/voice-changer/")]) == 1
    sent = posts(fake)[-1][3]
    assert sent["model_id"] == "eleven_voice_changer_v2" and sent["voice_changer_mode"] == "singing"
    [first] = [json.loads((f / "performance.json").read_text(encoding="utf-8")) for f in settings.performances_dir.iterdir()]
    p = first["provenance"]
    assert first["origin"] == "live" and p["label"] == "elevenlabs-live" and p["provider"] == "elevenlabs"
    assert p["model"] == "eleven_voice_changer_v2" and p["mode"] == "singing" and p["voice_id"] == "voice-rashed-test"
    assert p["request_id"].startswith("req_fake_") and p["character_cost"] == first["credits_charged"] == 69
    assert p["generated_at"].endswith("Z") and p["simulated"] is False
    assert StudioPerformance.from_dict(first).to_dict() == first

    code, out = run(trial, ["--upload-id", recording, "--yes"], s, provider_factory=as_real)
    assert code == 0 and "cached" in out
    assert len([p for p in posts(fake) if p[1].startswith("/v1/voice-changer/")]) == 1         # never regenerated
    second = [json.loads((f / "performance.json").read_text(encoding="utf-8")) for f in settings.performances_dir.iterdir()
              if f.name != first["id"]][0]
    q = second["provenance"]
    assert second["origin"] == "cached" and q["label"] == "elevenlabs-cached"
    assert q["request_id"] == p["request_id"] and q["generated_at"] == p["generated_at"] and q["credits_charged"] == 69


# ---------------------------------------------------------------- provenance labels

def test_labels():
    assert label_for("live", "elevenlabs") == "elevenlabs-live"
    assert label_for("cached", "elevenlabs") == "elevenlabs-cached"
    assert label_for("local", "local-dsp") == "local-dsp"
    assert label_for("mock", "mock") == "mock"
    assert set(LABELS) == {"elevenlabs-live", "elevenlabs-cached", "local-dsp", "mock"}


def test_a_forged_elevenlabs_label_is_dropped(settings):
    base = {"schema": "anyspeed.performance/1", "id": "x", "persona_id": "rashed", "source": {"kind": "sample", "title": "t", "license": "own"},
            "audio_url": "audio.wav", "duration_s": 1.0, "visemes_url": "visemes.json", "origin": "local", "provider": "local-dsp",
            "created_at": "2026-12-20T00:00:00Z"}
    forged = {**base, "provenance": {"schema": "anyspeed.provenance/1", "label": "elevenlabs-live", "provider": "local-dsp", "origin": "local"}}
    assert StudioPerformance.from_dict(forged).provenance is None
    assert "provenance" not in StudioPerformance.from_dict(base).to_dict()
