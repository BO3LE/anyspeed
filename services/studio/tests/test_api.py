"""The HTTP API of the contract's section 5, over a real socket on 127.0.0.1."""
from __future__ import annotations

import dataclasses
import io
import json
import time
from contextlib import contextmanager

import httpx
import pytest
import soundfile as sf

from anyspeed_contracts import ELEVENLABS_ATTRIBUTION, MAQAM_IDS, PERSONA_IDS, PROVIDERS, ExpressionTrack, MaqamSpec, Performance, PitchTrack, VisemeTrack

from studio import audio
from studio.app import create_app
from studio.providers import build_providers

from .conftest import REPO_TRACKS, as_real, live
from .fake_elevenlabs import FAKE_KEY, error_body
from .serving import Served

SAMPLE = {"kind": "sample"}


@contextmanager
def serve(settings, provider_factory=build_providers):
    app = create_app(settings, provider_factory=provider_factory)
    with Served(app) as served, httpx.Client(base_url=served.url, timeout=30, trust_env=False) as client:
        client.app = app
        yield client


def error_of(response) -> tuple[int, str]:
    body = response.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"} and body["error"]["message"]
    return response.status_code, body["error"]["code"]


def make(client, **body) -> dict:
    body.setdefault("persona_id", "rashed")
    body.setdefault("source", SAMPLE)
    body.setdefault("duration_s", 2.0)
    response = client.post("/v1/performances", json=body)
    assert response.status_code == 202, response.text
    job = response.json()
    assert set(job) - {"warnings"} == {"id", "status", "stage", "performance", "error"}       # warnings only when there are some
    return job


def wav_bytes(samples, rate=audio.SR) -> bytes:
    out = io.BytesIO()
    sf.write(out, samples, rate, format="WAV", subtype="PCM_16")
    return out.getvalue()


def tracks_by_licence() -> dict[str, str]:
    """One library track id per kind of licence, picked from the real (read-only) track list."""
    rows = json.loads(REPO_TRACKS.read_text(encoding="utf-8"))
    found: dict[str, str] = {}
    for row in rows:
        url = row["license"]["url"]
        kind = "nd" if "-nd" in url else "unverified" if "creativecommons.org" not in url else "by" if "/licenses/by/" in url else "other"
        found.setdefault(kind, row["id"])
    return found


# ---------------------------------------------------------------- reading

def test_health_says_what_is_real_and_what_is_a_stand_in(settings):
    with serve(settings) as client:
        health = client.get("/health").json()
    assert set(health) == {"ok", "version", "live", "providers", "stages"}
    assert health["ok"] is True and health["live"] is False
    assert set(health["providers"]) == set(PROVIDERS)
    assert health["providers"]["elevenlabs"]["available"] is False and "off" in health["providers"]["elevenlabs"]["reason"]
    assert health["providers"]["local-dsp"] == {"available": True, "reason": None}
    assert health["providers"]["mock"] == {"available": True, "reason": None}
    assert health["providers"]["seed-vc"]["available"] is False
    assert health["stages"] == {"separate": "pass-through", "voice": "auto: elevenlabs, then local-dsp", "pitch": "stand-in",
                                "maqam": "stand-in", "mix": "numpy-rms", "visemes": "stand-in"}


def test_personas_with_what_is_ready_for_each(settings):
    with serve(settings) as client:
        body = client.get("/v1/personas").json()
    assert [p["persona"]["id"] for p in body["personas"]] == list(PERSONA_IDS)
    for item in body["personas"]:
        assert set(item) == {"persona", "voices", "avatar"}
        # Each built-in persona has its avatar.json since Phase 4; the Studio passes it on as it is.
        assert item["avatar"]["schema"] == "anyspeed.persona.avatar/1" and item["avatar"]["persona_id"] == item["persona"]["id"]
        assert item["avatar"]["model_url"] == f"/models/personas/{item['persona']['id']}.glb"
        assert item["persona"]["schema"] == "anyspeed.persona/1" and item["persona"]["fictional"] is True
        assert set(item["voices"]) == set(PROVIDERS)
        assert item["voices"]["local-dsp"] == {"ready": True, "reason": None}
        assert item["voices"]["mock"] == {"ready": True, "reason": None}
        assert item["voices"]["elevenlabs"]["ready"] is False and item["voices"]["seed-vc"]["ready"] is False
    reasons = {p["persona"]["id"]: p["voices"]["elevenlabs"]["reason"] for p in body["personas"]}
    assert "voice_id is null" in reasons["layan"] and "off" in reasons["rashed"]      # rashed has a (test) voice, but live is off


def test_a_persona_becomes_ready_when_everything_is_in_place(settings, fake):
    with serve(live(settings, fake), as_real) as client:
        voices = {p["persona"]["id"]: p["voices"]["elevenlabs"] for p in client.get("/v1/personas").json()["personas"]}
        assert client.get("/health").json()["live"] is True
    assert voices["rashed"] == {"ready": True, "reason": None} and voices["nova"]["ready"] is True
    assert voices["layan"]["ready"] is False and "voice_id is null" in voices["layan"]["reason"]


def test_maqamat(settings):
    with serve(settings) as client:
        body = client.get("/v1/maqamat").json()
    assert [MaqamSpec.from_dict(m).id for m in body["maqamat"]] == list(MAQAM_IDS)


def test_credits_from_the_ledger_when_live_is_off(settings):
    with serve(settings) as client:
        credits = client.get("/v1/credits").json()
    assert credits == {"provider": "elevenlabs", "live": False, "source": "ledger", "tier": None, "limit": None, "used": None,
                       "remaining": None, "resets_at": None,
                       "ledger": {"month_cap": 8500, "month_spent": 0, "live_reserve": 1800, "presentation": False}}
    with serve(dataclasses.replace(settings, presentation=True)) as client:      # a server switch; no request can set it
        assert client.get("/v1/credits").json()["ledger"]["presentation"] is True
        body = {"persona_id": "rashed", "source": SAMPLE, "provider": "mock", "duration_s": 1.0, "presentation": False}
        assert client.post("/v1/performances", json=body).status_code == 202
        assert client.get("/v1/credits").json()["ledger"]["presentation"] is True


def test_credits_from_the_account_when_live_is_on(settings, fake):
    with serve(live(settings, fake), as_real) as client:
        before = client.get("/v1/credits").json()
        assert (before["source"], before["live"], before["tier"], before["limit"], before["used"], before["remaining"]) == (
            "account", True, "free", 10000, 1200, 8800)
        assert before["resets_at"].endswith("Z") and fake.conversions == 0
        job = make(client, allow_live=True)
        assert job["performance"]["origin"] == "live"
        assert client.app.state.ledger.month_spent("elevenlabs") == 46
        assert client.get("/v1/credits").json()["ledger"]["month_spent"] == 46


def test_an_account_read_that_fails_says_why_in_the_console_only(settings, fake, caplog):
    text = "zz-text-from-the-provider-zz"
    fake.subscription_response = (403, error_body("insufficient_permissions", f"The key may not do this. {text}", type_="authorization_error"))
    with caplog.at_level("WARNING", logger="studio.app"), serve(live(settings, fake), as_real) as client:
        credits = client.get("/v1/credits")
    body = credits.json()
    assert (body["source"], body["tier"], body["limit"], body["remaining"]) == ("ledger", None, None, None)      # the contract's shape, no error
    said = [record.getMessage() for record in caplog.records if record.name == "studio.app" and "could not be read" in record.getMessage()]
    assert len(said) == 1 and "permission" in said[0] and "HTTP 403, insufficient_permissions" in said[0], said
    for line in said + [credits.text]:
        assert FAKE_KEY not in line and text not in line


def test_a_paid_account_switches_live_off(settings, fake):
    fake.tier = "creator"
    with serve(live(settings, fake), as_real) as client:
        credits = client.get("/v1/credits").json()
        assert (credits["tier"], credits["live"]) == ("creator", False)             # shown, and refused
        health = client.get("/health").json()
        assert health["live"] is False and "not 'free'" in health["providers"]["elevenlabs"]["reason"]
        assert make(client, allow_live=True)["performance"]["origin"] == "local"
    assert fake.conversions == 0


# ---------------------------------------------------------------- estimates

def test_estimate(settings, fake):
    with serve(settings) as client:
        default = client.post("/v1/estimate", json={"persona_id": "rashed", "duration_s": 15}).json()
        assert set(default) == {"provider", "credits", "cached", "allowed", "reason"}
        assert (default["provider"], default["credits"], default["cached"], default["allowed"]) == ("local-dsp", 0, False, True)
        strict = client.post("/v1/estimate", json={"persona_id": "rashed", "duration_s": 15, "provider": "elevenlabs"}).json()
        assert (strict["provider"], strict["credits"], strict["allowed"]) == ("elevenlabs", 300, False)
        long = client.post("/v1/estimate", json={"persona_id": "rashed", "duration_s": 40}).json()
        assert long["allowed"] is False and "15" in long["reason"]
        assert error_of(client.post("/v1/estimate", json={"persona_id": "ghost", "duration_s": 5})) == (404, "unknown_persona")
        assert error_of(client.post("/v1/estimate", json={"persona_id": "rashed"})) == (400, "bad_request")
    with serve(live(settings, fake), as_real) as client:
        request = {"persona_id": "rashed", "duration_s": 2.0, "source": SAMPLE}
        fresh = client.post("/v1/estimate", json=request).json()
        assert (fresh["provider"], fresh["credits"], fresh["cached"], fresh["allowed"]) == ("elevenlabs", 40, False, True)
        assert fake.conversions == 0                                                # an estimate converts nothing
        make(client, allow_live=True)
        again = client.post("/v1/estimate", json=request).json()
        assert (again["credits"], again["cached"], again["allowed"]) == (0, True, True)


# ---------------------------------------------------------------- performances

def test_a_mock_performance_end_to_end(settings):
    with serve(settings) as client:
        job = make(client, provider="mock", persona_id="nova")
        assert job["status"] == "done" and job["stage"] is None and job["error"] is None
        performance = Performance.from_dict(job["performance"])
        assert (performance.id, performance.persona_id, performance.origin, performance.provider) == (job["id"], "nova", "mock", "mock")
        assert client.get(f"/v1/performances/{job['id']}").json() == job
        base = f"/v1/performances/{job['id']}/files/"
        assert client.get(base + "performance.json").json() == job["performance"]
        audio_response = client.get(base + performance.audio_url)
        assert audio_response.headers["content-type"] == performance.audio_mime == "audio/wav"
        assert len(audio.load_vocal(audio_response.content)) == 2 * audio.SR
        assert VisemeTrack.from_dict(client.get(base + performance.visemes_url).json()).duration_s == 2.0
        assert len(ExpressionTrack.from_dict(client.get(base + performance.expression_url).json()).energy) == 100
        assert abs(PitchTrack.from_dict(client.get(base + performance.pitch_url).json()).duration_s - 2.0) < 0.02


def test_jobs_run_in_the_background(settings):
    with serve(dataclasses.replace(settings, inline_jobs=False)) as client:
        job = make(client, provider="mock", duration_s=4.0)
        assert job["status"] in ("queued", "running", "done")
        deadline = time.time() + 30
        while job["status"] not in ("done", "failed") and time.time() < deadline:
            time.sleep(0.05)
            job = client.get(f"/v1/performances/{job['id']}").json()
            assert job["stage"] in (None, "separate", "voice", "pitch", "maqam", "mix", "visemes")
        assert job["status"] == "done" and job["performance"]["duration_s"] == 4.0


def test_a_finished_performance_survives_a_restart(settings):
    with serve(settings) as client:
        job = make(client, provider="mock")
    with serve(settings) as client:                                                # a new process would see the same folder
        assert client.get(f"/v1/performances/{job['id']}").json() == job


def test_the_default_request_is_local_and_free(settings):
    with serve(settings) as client:
        performance = make(client)["performance"]
    assert (performance["origin"], performance["provider"], performance["credits_charged"], performance["attribution"]) == (
        "local", "local-dsp", 0, None)


def test_live_cached_and_the_attribution_over_http(settings, fake):
    with serve(live(settings, fake), as_real) as client:
        no_consent = make(client)["performance"]
        assert no_consent["origin"] == "local" and fake.requests == []              # allow_live was not sent
        first = make(client, allow_live=True)["performance"]
        assert (first["origin"], first["provider"], first["attribution"]) == ("live", "elevenlabs", ELEVENLABS_ATTRIBUTION)
        assert (first["credits_estimated"], first["credits_charged"]) == (40, 46)
        second = make(client, allow_live=True)["performance"]
        assert (second["origin"], second["credits_charged"], second["attribution"]) == ("cached", 0, ELEVENLABS_ATTRIBUTION)
        assert make(client)["performance"]["origin"] == "cached"                    # a cached result needs no consent
    assert fake.conversions == 1


def test_a_local_test_server_gives_mock_labels_over_http(settings, fake):
    with serve(live(settings, fake)) as client:                                    # the ordinary provider factory
        assert "labelled mock" in client.get("/health").json()["providers"]["elevenlabs"]["reason"]
        assert client.get("/v1/credits").json()["source"] == "mock"
        performance = make(client, allow_live=True)["performance"]
    assert (performance["origin"], performance["provider"], performance["attribution"]) == ("mock", "mock", None)


def test_naming_elevenlabs_is_strict(settings, fake):
    with serve(settings) as client:
        body = {"persona_id": "layan", "source": SAMPLE, "provider": "elevenlabs", "allow_live": True}
        assert error_of(client.post("/v1/performances", json=body)) == (403, "live_disabled")       # known at once
        job = make(client, provider="elevenlabs", persona_id="rashed")             # a voice exists: the cache is checked first
        assert job["status"] == "failed" and job["performance"] is None and job["error"]["code"] == "live_disabled"
        assert error_of(client.post("/v1/performances", json={**body, "provider": "seed-vc"})) == (503, "provider_unavailable")
    fake.fail = "copyright"
    with serve(live(settings, fake), as_real) as client:
        assert make(client, provider="elevenlabs", allow_live=True)["error"]["code"] == "copyrighted_material"
        assert make(client, allow_live=True)["performance"]["origin"] == "local"   # "auto" falls through instead
        fake.fail = "quota"
        assert make(client, provider="elevenlabs", allow_live=True, seed=1)["error"]["code"] == "budget_exceeded"
        body["persona_id"] = "layan"
        assert error_of(client.post("/v1/performances", json=body)) == (503, "provider_unavailable")   # no voice designed


# ---------------------------------------------------------------- request errors

def test_request_errors(settings):
    with serve(settings) as client:
        post = lambda **body: client.post("/v1/performances", json={"persona_id": "rashed", "source": SAMPLE, **body})   # noqa: E731
        assert error_of(post(persona_id="ghost")) == (404, "unknown_persona")
        assert error_of(post(maqam_id="lydian")) == (404, "unknown_maqam")
        assert error_of(post(duration_s=15.5)) == (400, "too_long")
        assert error_of(post(duration_s=301, allow_long=True)) == (400, "too_long")
        assert error_of(post(duration_s=0)) == (400, "bad_request")
        assert error_of(post(start_s=-1)) == (400, "bad_request")
        assert error_of(post(provider="some-cloud")) == (400, "bad_request")
        assert error_of(post(allow_live="true")) == (400, "bad_request")           # consent is a real boolean, not a string
        assert error_of(post(allow_long=1)) == (400, "bad_request")
        assert error_of(post(seed=-1)) == (400, "bad_request")
        assert error_of(post(seed=1.5)) == (400, "bad_request")
        assert error_of(post(tonic_hz=5)) == (400, "bad_request")
        assert error_of(post(source={"kind": "tape"})) == (400, "bad_request")
        assert error_of(post(source={"kind": "library"})) == (400, "bad_request")
        assert error_of(post(source={"kind": "sample", "track_id": "nope"})) == (404, "not_found")
        assert error_of(post(source={"kind": "recording", "upload_id": "0" * 32})) == (404, "not_found")
        assert error_of(client.post("/v1/performances", json=[1, 2])) == (400, "bad_request")
        assert error_of(client.post("/v1/performances", content=b"{not json", headers={"content-type": "application/json"})) == (400, "bad_request")
        assert error_of(client.post("/v1/performances", content=b'{"persona_id":"rashed"}', headers={"content-type": "text/plain"})) == (415, "bad_request")
        assert error_of(client.get("/v1/performances/" + "0" * 32)) == (404, "not_found")
        assert error_of(client.get("/v1/performances/not-an-id")) == (404, "not_found")
        assert error_of(client.get("/v1/nothing-here")) == (404, "not_found")
        job = make(client, provider="mock")
        for name in ("vocal.wav", "..%2F..%2Fledger.sqlite3", "performance.json.bak", "meta.json"):
            assert error_of(client.get(f"/v1/performances/{job['id']}/files/{name}"))[0] == 404


def test_a_longer_excerpt_needs_allow_long(settings):
    with serve(settings) as client:
        job = make(client, provider="mock", duration_s=15.5, allow_long=True)
        assert job["performance"]["duration_s"] == 15.5
        default = make(client, provider="mock", duration_s=None)                    # no duration: 15 s, never more
        assert default["performance"]["duration_s"] == 15.0
        tail = make(client, provider="mock", start_s=14.0, duration_s=10.0)         # past the end: what is left
        assert tail["performance"]["source"]["start_s"] == 14.0 and tail["performance"]["duration_s"] == pytest.approx(2.0, abs=0.01)
        late = client.post("/v1/performances", json={"persona_id": "rashed", "source": SAMPLE, "start_s": 60})
        assert late.status_code == 202 and late.json()["error"]["code"] == "bad_request"


# ---------------------------------------------------------------- library tracks and their licences

def test_a_no_derivatives_track_is_refused(settings):
    ids = tracks_by_licence()
    with serve(settings) as client:
        refused = client.post("/v1/performances", json={"persona_id": "rashed", "source": {"kind": "library", "track_id": ids["nd"]}})
        assert error_of(refused) == (403, "license_forbids_changes") and "does not allow modified versions" in refused.json()["error"]["message"]
        unverified = client.post("/v1/performances", json={"persona_id": "rashed", "source": {"kind": "library", "track_id": ids["unverified"]}})
        assert error_of(unverified) == (403, "license_forbids_changes")
        unknown = client.post("/v1/performances", json={"persona_id": "rashed", "source": {"kind": "library", "track_id": "no-such-track"}})
        assert error_of(unknown) == (404, "not_found")
        missing_audio = client.post("/v1/performances", json={"persona_id": "rashed", "source": {"kind": "library", "track_id": ids["by"]}})
        assert missing_audio.status_code == 202 and missing_audio.json()["error"]["code"] == "not_found"     # allowed, but the audio is not here


def test_an_allowed_track_is_sung_and_carries_its_licence(settings, sample):
    ids = tracks_by_licence()
    row = next(r for r in json.loads(REPO_TRACKS.read_text(encoding="utf-8")) if r["id"] == ids["by"])
    settings.library_audio_dir.mkdir(parents=True)
    audio.write_mp3(settings.library_audio_dir / row["audio_file"], sample[: 6 * audio.SR])      # a stand-in file: the test tone, not the song
    with serve(settings) as client:
        job = make(client, provider="mock", source={"kind": "library", "track_id": row["id"]}, start_s=1.0, duration_s=3.0)
    source = job["performance"]["source"]
    not_separated = ("The song was not separated into stems (the separation environment is not installed); "
                     "the whole mix was treated as the vocal.")
    assert job["warnings"] == job["performance"]["warnings"] == [not_separated]      # and no path of this machine in it
    assert (source["kind"], source["track_id"], source["title"], source["artist"]) == ("library", row["id"], row["title"], row["artist"])
    assert (source["license"], source["license_url"]) == (row["license"]["name"], row["license"]["url"])
    assert (source["start_s"], source["duration_s"]) == (1.0, 3.0)


def test_the_licence_counts_of_the_library():
    """Measured on the real track list; docs/STUDIO.md quotes these numbers."""
    from studio import licenses
    rows = json.loads(REPO_TRACKS.read_text(encoding="utf-8"))
    counts = {licenses.ALLOWS: 0, licenses.FORBIDS: 0, licenses.UNVERIFIED: 0}
    for row in rows:
        counts[licenses.classify(row["license"]["name"], row["license"]["url"])[0]] += 1
    assert len(rows) == 500
    assert counts == {licenses.ALLOWS: 213, licenses.FORBIDS: 241, licenses.UNVERIFIED: 46}
    cleared = licenses.classify("Public Domain / Sound Recording Common Law Protection", "https://freemusicarchive.org/Sound_Recording_Common_Law",
                                extra_allowed=("https://freemusicarchive.org/Sound_Recording_Common_Law",))
    assert cleared[0] == licenses.ALLOWS
    assert licenses.classify("CC BY-NC-ND 4.0", "")[0] == licenses.FORBIDS
    assert licenses.classify("Attribution-NoDerivs", None)[0] == licenses.FORBIDS
    assert licenses.classify("All rights reserved", None)[0] == licenses.UNVERIFIED


# ---------------------------------------------------------------- uploads

def test_a_recording_can_be_handed_over_and_sung(settings, sample):
    with serve(settings) as client:
        files = {"file": ("my take.wav", wav_bytes(sample[: 3 * audio.SR]), "audio/wav")}
        response = client.post("/v1/uploads", files=files, data={"license": "Own recording by the team; changes allowed"})
        assert response.status_code == 200, response.text
        upload = response.json()
        assert set(upload) == {"upload_id", "duration_s"} and upload["duration_s"] == 3.0
        job = make(client, provider="mock", source={"kind": "recording", "upload_id": upload["upload_id"]}, duration_s=None)
        source = job["performance"]["source"]
        assert (source["kind"], source["title"], source["license"], source["duration_s"]) == (
            "recording", "my take", "Own recording by the team; changes allowed", 3.0)
    stored = list(settings.uploads_dir.iterdir())
    assert len(stored) == 1 and sorted(p.name for p in stored[0].iterdir()) == ["audio.wav", "meta.json"]      # it stays on this machine


def test_upload_errors(settings, sample):
    small = dataclasses.replace(settings, max_upload_bytes=100_000)
    clip = wav_bytes(sample[: audio.SR])                                           # about 88 kB
    with serve(small) as client:
        ok = lambda payload, **kw: client.post("/v1/uploads", files={"file": ("a.wav", payload, "audio/wav")}, **kw)      # noqa: E731
        assert ok(clip, data={"license": "own recording"}).status_code == 200
        assert error_of(ok(clip + clip + clip, data={"license": "own recording"})) == (413, "upload_too_large")
        assert error_of(ok(clip, data={"license": "CC BY-NC-ND 4.0"})) == (403, "license_forbids_changes")
        assert error_of(ok(clip, data={"license": "  "})) == (400, "bad_request")
        assert error_of(ok(clip)) == (400, "bad_request")                          # no licence stated
        assert error_of(ok(b"not audio at all" * 20, data={"license": "own recording"})) == (400, "bad_request")
        assert error_of(ok(wav_bytes(sample[:2000]), data={"license": "own recording"})) == (400, "bad_request")     # 45 ms
        assert error_of(client.post("/v1/uploads", data={"license": "own recording"})) == (415, "bad_request")
        assert error_of(client.post("/v1/uploads", json={"license": "x"})) == (415, "bad_request")
    assert len(list(small.uploads_dir.iterdir())) == 1                             # nothing refused was kept


# ---------------------------------------------------------------- local only

def test_only_local_requests_and_the_web_apps_origin_are_served(settings):
    with serve(settings) as client:
        assert error_of(client.get("/health", headers={"host": "studio.example.com"})) == (403, "bad_request")      # DNS rebinding
        assert error_of(client.get("/health", headers={"origin": "https://example.com"})) == (403, "bad_request")
        body = {"persona_id": "rashed", "source": SAMPLE, "provider": "mock", "duration_s": 1.0}
        assert error_of(client.post("/v1/performances", json=body, headers={"origin": "https://example.com"})) == (403, "bad_request")
        assert not list(settings.performances_dir.glob("*")) if settings.performances_dir.exists() else True
        allowed = client.get("/health", headers={"origin": "http://localhost:3000"})
        assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
        preflight = client.options("/v1/performances", headers={"origin": "http://localhost:3000", "access-control-request-method": "POST",
                                                                "access-control-request-headers": "content-type"})
        assert preflight.status_code == 200 and "POST" in preflight.headers["access-control-allow-methods"]
        refused = client.options("/v1/performances", headers={"origin": "https://example.com", "access-control-request-method": "POST"})
        assert refused.status_code == 400
        assert client.get("/health", headers={"host": "localhost:8100"}).status_code == 200


def test_a_broken_persona_folder_is_left_out_and_said_at_start(settings, caplog):
    (settings.personas_dir / "ghost").mkdir()                                      # a folder with no persona.json
    with caplog.at_level("WARNING", logger="studio.app"), serve(settings) as client:
        listed = [p["persona"]["id"] for p in client.get("/v1/personas").json()["personas"]]
    assert listed == list(PERSONA_IDS)
    assert any("ghost" in record.getMessage() and "no persona.json" in record.getMessage() for record in caplog.records)


# ---------------------------------------------------------------- contract 1.1

def test_a_job_without_warnings_has_the_same_shape_as_before(settings):
    with serve(settings) as client:
        quiet = make(client, provider="mock")
        assert set(quiet) == {"id", "status", "stage", "performance", "error"} and "warnings" not in quiet["performance"]
        noted = make(client, provider="mock", maqam_id="rast")                  # the stand-in cannot retune
        assert noted["performance"]["maqam_id"] is None
        assert noted["warnings"] == noted["performance"]["warnings"] and "not retuned" in noted["warnings"][0].lower()
        assert client.get(f"/v1/performances/{noted['id']}").json() == noted
        asked = make(client, allow_live=True)                                   # asked for live while live is off
        assert asked["performance"]["origin"] == "local" and "live_disabled" in asked["warnings"][0]


def test_a_fifth_persona_sings_without_a_code_change(settings):
    from studio.personas import create_persona
    with serve(settings) as client:                                             # the service is already running
        assert error_of(client.post("/v1/performances", json={"persona_id": "mariam", "source": SAMPLE})) == (404, "unknown_persona")
        create_persona(settings.personas_dir, "mariam", name="Mariam", style="indie folk", voice_brief="soft, breathy female",
                       formant_ratio=1.08)
        listed = client.get("/v1/personas").json()["personas"]
        assert [p["persona"]["id"] for p in listed] == [*PERSONA_IDS, "mariam"]
        voices = listed[-1]["voices"]
        assert voices["local-dsp"]["ready"] and voices["mock"]["ready"] and "voice_id is null" in voices["elevenlabs"]["reason"]
        local = make(client, persona_id="mariam")
        assert (local["performance"]["persona_id"], local["performance"]["origin"], local["performance"]["provider"]) == ("mariam", "local", "local-dsp")
        assert Performance.from_dict(local["performance"]).persona_id == "mariam"
        estimate = client.post("/v1/estimate", json={"persona_id": "mariam", "duration_s": 5, "source": SAMPLE}).json()
        assert (estimate["provider"], estimate["credits"], estimate["allowed"]) == ("local-dsp", 0, True)
        assert error_of(client.post("/v1/performances", json={"persona_id": "../rashed", "source": SAMPLE})) == (404, "unknown_persona")


def test_every_error_code_of_the_contract_has_a_status():
    from anyspeed_contracts import STUDIO_ERROR_CODES
    from studio.errors import HTTP_STATUS, StudioError
    assert set(HTTP_STATUS) == set(STUDIO_ERROR_CODES)
    assert all(400 <= HTTP_STATUS[code] <= 599 for code in STUDIO_ERROR_CODES)
    with pytest.raises(ValueError):
        StudioError("made_up_code", "x")


# ---------------------------------------------------------------- contract 1.2: the library on the Stage

TRACK_KEYS = {"id", "title", "artist", "genre", "license", "license_url", "duration_s", "audio_url", "singing"}


def library_rows() -> tuple[list[dict], list[dict]]:
    """(every row of the real track list, the rows whose licence allows a changed version)."""
    from studio import licenses
    rows = json.loads(REPO_TRACKS.read_text(encoding="utf-8"))
    allowed = [r for r in rows if licenses.classify(r["license"]["name"], r["license"]["url"])[0] == licenses.ALLOWS]
    return rows, allowed


def test_tracks_lists_only_what_a_persona_may_sing_and_what_is_on_this_machine(settings, sample):
    rows, allowed = library_rows()
    by_id = {r["id"]: r for r in rows}
    ids = tracks_by_licence()
    here = allowed[:3]
    settings.library_audio_dir.mkdir(parents=True)
    with serve(settings) as client:
        assert client.get("/v1/tracks").json() == {"tracks": [], "eligible": 0, "total": 500}       # allowed, but no audio here yet
        for row in (*here, by_id[ids["nd"]], by_id[ids["unverified"]]):                             # stand-in files: the test tone
            audio.write_mp3(settings.library_audio_dir / row["audio_file"], sample[: 4 * audio.SR])
        body = client.get("/v1/tracks").json()
        assert set(body) == {"tracks", "eligible", "total"} and (body["eligible"], body["total"]) == (3, 500)
        tracks = body["tracks"]
        assert {t["id"] for t in tracks} == {r["id"] for r in here}                                 # the ND and the unverified one are not offered
        assert [t["title"].casefold() for t in tracks] == sorted(t["title"].casefold() for t in tracks)
        for track in tracks:
            row = by_id[track["id"]]
            assert set(track) == TRACK_KEYS
            assert (track["title"], track["artist"], track["genre"]) == (row["title"], row["artist"], row["genre"])
            assert (track["license"], track["license_url"]) == (row["license"]["name"], row["license"]["url"])
            assert track["audio_url"] == f"/v1/tracks/{track['id']}/audio" and abs(track["duration_s"] - 4.0) < 0.1
        assert client.get("/v1/tracks").json() == body                                              # asked again: the same answer


def test_a_listed_track_can_be_previewed_and_nothing_else_can(settings, sample):
    rows, allowed = library_rows()
    by_id = {r["id"]: r for r in rows}
    ids = tracks_by_licence()
    here, absent = allowed[0], allowed[1]
    settings.library_audio_dir.mkdir(parents=True)
    for row in (here, by_id[ids["nd"]], by_id[ids["unverified"]]):
        audio.write_mp3(settings.library_audio_dir / row["audio_file"], sample[: 4 * audio.SR])
    (settings.library_audio_dir.parent / "ledger.sqlite3").write_bytes(b"not a track")
    on_disk = (settings.library_audio_dir / here["audio_file"]).read_bytes()
    with serve(settings) as client:
        [track] = client.get("/v1/tracks").json()["tracks"]
        whole = client.get(track["audio_url"], headers={"origin": "http://localhost:3000"})         # the local web app may fetch it
        assert whole.status_code == 200 and whole.headers["content-type"] == "audio/mpeg" and whole.content == on_disk
        assert whole.headers["access-control-allow-origin"] == "http://localhost:3000"
        part = client.get(track["audio_url"], headers={"range": "bytes=100-299"})                   # a player seeks with ranges
        assert part.status_code == 206 and part.content == on_disk[100:300]
        assert part.headers["content-range"] == f"bytes 100-299/{len(on_disk)}"
        for refused in (ids["nd"], ids["unverified"], absent["id"], "no-such-track", "..%2Fledger.sqlite3", "%2E%2E", here["audio_file"]):
            assert error_of(client.get(f"/v1/tracks/{refused}/audio")) == (404, "not_found"), refused
        assert error_of(client.get(track["audio_url"], headers={"origin": "https://example.com"})) == (403, "bad_request")


def test_a_licence_the_team_has_cleared_joins_the_list(settings, sample):
    rows, _ = library_rows()
    unverified = next(r for r in rows if r["id"] == tracks_by_licence()["unverified"])
    settings.library_audio_dir.mkdir(parents=True)
    audio.write_mp3(settings.library_audio_dir / unverified["audio_file"], sample[: 2 * audio.SR])
    with serve(settings) as client:
        assert client.get("/v1/tracks").json()["eligible"] == 0
    cleared = dataclasses.replace(settings, extra_allowed_licenses=(unverified["license"]["url"],))
    with serve(cleared) as client:                                                                  # the same rule a request goes through
        assert [t["id"] for t in client.get("/v1/tracks").json()["tracks"]] == [unverified["id"]]
        assert client.get(f"/v1/tracks/{unverified['id']}/audio").status_code == 200


def test_a_performance_serves_the_original_excerpt_it_was_made_from(settings, sample):
    _, allowed = library_rows()
    row = allowed[0]
    settings.library_audio_dir.mkdir(parents=True)
    audio.write_mp3(settings.library_audio_dir / row["audio_file"], sample[: 6 * audio.SR])
    with serve(settings) as client:
        job = make(client, provider="mock", source={"kind": "library", "track_id": row["id"]}, start_s=1.0, duration_s=3.0)
        performance = Performance.from_dict(job["performance"])
        assert performance.original_url == "original.wav" and job["performance"]["original_url"] == "original.wav"
        response = client.get(f"/v1/performances/{job['id']}/files/original.wav")
        assert response.status_code == 200 and response.headers["content-type"] == "audio/wav"
        heard, rate = sf.read(io.BytesIO(response.content), dtype="float32")
        cut = audio.excerpt(audio.load_vocal(settings.library_audio_dir / row["audio_file"]), 1.0, 3.0)
        assert rate == audio.SR and len(heard) == len(cut) == 3 * audio.SR and float(abs(heard - cut).max()) < 2 / 32768
        assert error_of(client.get(f"/v1/performances/{job['id']}/files/original.mp3")) == (404, "not_found")     # only what was written
        tone = make(client, provider="mock")                                                       # every kind of source has one
        assert tone["performance"]["original_url"] == "original.wav"
    with serve(dataclasses.replace(settings, output_format="mp3")) as client:
        job = make(client, provider="mock")
        assert job["performance"]["original_url"] == "original.mp3"
        response = client.get(f"/v1/performances/{job['id']}/files/original.mp3")
        assert response.status_code == 200 and response.headers["content-type"] == "audio/mpeg"
