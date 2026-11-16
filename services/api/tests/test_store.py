import json

from anyspeed.service import new_run_id
from anyspeed.store import NullStore, UpstashStore, clean_client_id, store_from_env


def test_client_id_validation():
    assert clean_client_id("abcDEF12-_xyz") == "abcDEF12-_xyz"
    for bad in (None, "", "short", "has space 12345", "x" * 65, "semi;colon123"):
        assert clean_client_id(bad) is None


def test_store_selection_from_env():
    assert isinstance(store_from_env({}), NullStore)
    s = store_from_env({"KV_REST_API_URL": "https://example.upstash.io/", "KV_REST_API_TOKEN": "t"})
    assert isinstance(s, UpstashStore) and s.url == "https://example.upstash.io" and s.persistent


def test_upstash_commands_and_failure_tolerance(monkeypatch):
    sent = []
    store = UpstashStore("https://example.upstash.io", "t")
    monkeypatch.setattr(store, "_pipeline", lambda cmds: sent.append(cmds) or [{"result": [json.dumps({"id": "run_1"})]}])
    store.add({"id": "run_1"}, "client-abc-123")
    names = [c[0] for c in sent[0]]
    assert names == ["LPUSH", "LTRIM", "INCR", "LPUSH", "LTRIM", "EXPIRE"]
    assert sent[0][3][1] == "anyspeed:client:client-abc-123"
    assert store.recent(None, 10) == [{"id": "run_1"}]

    def boom(_):
        raise OSError("network down")

    monkeypatch.setattr(store, "_pipeline", boom)
    store.add({"id": "run_2"}, None)                 # must not raise
    assert store.recent(None, 10) == [] and store.total() is None


def test_run_ids_are_unique_and_time_sortable():
    a, b = new_run_id(1_000_000), new_run_id(2_000_000)
    assert a < b and len(a) == 24 and a.startswith("run_")
    assert len({new_run_id() for _ in range(200)}) == 200
