import importlib

import numpy as np
import pytest
from fastapi.testclient import TestClient

from anyspeed.audio import encode_wav_pcm16

FS = 8000


@pytest.fixture(scope="module")
def client(data_dir):
    mp = pytest.MonkeyPatch()
    mp.setenv("ANYSPEED_DATA_DIR", data_dir)
    mp.setenv("AUDIO_BASE_URL", "https://audio.example/previews/")
    mp.setenv("ANYSPEED_RATE_LIMIT", "40")
    for key in ("KV_REST_API_URL", "KV_REST_API_TOKEN", "UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"):
        mp.delenv(key, raising=False)
    import app.main as main

    main = importlib.reload(main)
    yield TestClient(main.app)
    mp.undo()


def wav(x):
    return encode_wav_pcm16(x, FS)


def test_health_and_stats(client):
    h = client.get("/health").json()
    assert h["status"] == "ok"
    assert h["engines"]["classic"]["tracks"] == 6 and h["engines"]["peaknet"]["params"] == 169_296
    s = client.get("/v1/stats").json()
    assert s["tracks"] == 6 and s["embedding_dim"] == 128 and s["runs_total"] is None


def test_tracks_listing_search_and_lookup(client):
    r = client.get("/v1/tracks", params={"limit": 4}).json()
    assert r["total"] == 6 and len(r["items"]) == 4 and r["genres"] == ["Electronic", "Rock"]
    assert r["items"][0]["audio_url"] == "https://audio.example/previews/000000.mp3"
    assert client.get("/v1/tracks", params={"genre": "Rock"}).json()["total"] == 3
    assert client.get("/v1/tracks", params={"q": "synthetic 4"}).json()["items"][0]["id"] == "000004"
    assert client.get("/v1/tracks/000002").json()["title"] == "Synthetic 2"
    missing = client.get("/v1/tracks/999999")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "track_not_found"


def test_identify_finds_the_track_with_both_engines(client, library):
    start = 3 * FS + 777
    clip = library[4][start : start + 10 * FS]
    r = client.post("/v1/identify", params={"source": "speedlab", "true_track_id": "000004", "true_speed": 1.0, "true_pitch_st": 2.0, "client_id": "test-client-1"},
                    content=wav(clip), headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"].startswith("run_") and body["clip"]["duration_s"] == 10.0 and body["clip"]["source"] == "speedlab"
    assert body["truth"] == {"track_id": "000004", "speed": 1.0, "pitch_st": 2.0}
    assert body["agreement"] == "both_same"
    for name in ("classic", "peaknet"):
        e = body["engines"][name]
        assert e["matched"] and e["track"]["id"] == "000004", name
        assert 0.5 <= e["confidence"] <= 1.0 and e["latency_ms"] > 0
        assert e["candidates"][0]["track_id"] == "000004"
        assert abs(e["offset_s"] - start / FS) < 0.3
    assert body["engines"]["classic"]["speed"] is None
    assert abs(body["engines"]["peaknet"]["speed"] - 1.0) < 0.05
    dbg = body["engines"]["peaknet"]["debug"]
    assert dbg["n_segments"] == 19 and dbg["line"] and len(dbg["peaks"]) > 0 and len(dbg["matches"]) > 0
    assert len(body["engines"]["classic"]["debug"]["peaks"]) > 0


def test_identify_without_debug_and_single_engine(client, library):
    r = client.post("/v1/identify", params={"debug": 0, "engines": "peaknet"}, content=wav(library[1][: 6 * FS])).json()
    assert r["engines"]["peaknet"]["debug"] is None and r["engines"]["peaknet"]["matched"]
    assert r["engines"]["classic"]["matched"] is False and r["engines"]["classic"]["latency_ms"] == 0
    assert r["agreement"] == "peaknet_only"


def test_other_sample_rates_are_accepted(client, library):
    from anyspeed.audio import resample

    up = resample(library[2][2 * FS : 10 * FS], FS, 44100)
    r = client.post("/v1/identify", content=encode_wav_pcm16(up, 44100)).json()
    assert r["clip"]["sample_rate"] == 8000 and abs(r["clip"]["duration_s"] - 8.0) < 0.01
    assert r["engines"]["peaknet"]["track"]["id"] == "000002" and r["engines"]["classic"]["track"]["id"] == "000002"


def test_silence_is_not_matched(client):
    r = client.post("/v1/identify", content=wav(np.zeros(5 * FS, np.float32))).json()
    assert r["agreement"] == "none" and r["clip"]["rms_db"] <= -100
    assert r["engines"]["peaknet"]["track"] is None and r["engines"]["classic"]["track"] is None


@pytest.mark.parametrize("content,params,status,code", [
    (wav(np.zeros(4000, np.float32)), {}, 422, "clip_too_short"),
    (b"definitely not a wav", {}, 415, "bad_audio"),
    (b"", {}, 422, "empty_body"),
    (b"x" * (4 * 1024 * 1024 + 1), {}, 413, "clip_too_large"),
    (wav(np.zeros(FS, np.float32)), {"source": "radio"}, 422, "invalid_parameter"),
    (wav(np.zeros(FS, np.float32)), {"engines": "shazam"}, 422, "invalid_parameter"),
    (wav(np.zeros(FS, np.float32)), {"true_track_id": "nope"}, 422, "invalid_parameter"),
    (wav(np.zeros(FS, np.float32)), {"true_speed": 0}, 422, "invalid_parameter"),
])
def test_identify_errors_use_the_contract_shape(client, content, params, status, code):
    r = client.post("/v1/identify", params=params, content=content)
    assert r.status_code == status, r.text
    assert r.json()["error"]["code"] == code and r.json()["error"]["message"]


def test_history_and_eval_without_store(client):
    assert client.get("/v1/history").json() == {"persistent": False, "items": []}
    r = client.get("/v1/eval")
    assert r.status_code == 404 and r.json()["error"]["code"] == "eval_unavailable"
    assert client.get("/nope").json()["error"]["code"] == "not_found"


def test_rate_limit(client):
    codes = [client.post("/v1/identify", content=wav(np.zeros(FS, np.float32)), headers={"x-forwarded-for": "203.0.113.9"}).status_code for _ in range(45)]
    assert codes[:40] == [200] * 40 and set(codes[40:]) == {429}
