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


def test_decision_table_interpolates_by_clip_length():
    from anyspeed.service import DecisionTable

    table = DecisionTable({"by_length": [
        {"seconds": 2.0, "classic": 12, "peaknet": 0.70, "peaknet_margin": 0.12, "peaknet_floor": 0.58},
        {"seconds": 6.0, "classic": 14, "peaknet": 0.60, "peaknet_margin": 0.10, "peaknet_floor": 0.46},
        {"seconds": 10.0, "classic": 16, "peaknet": 0.54, "peaknet_margin": 0.09, "peaknet_floor": 0.41},
    ]})
    assert table.at(1.0) == table.at(2.0)                       # held below the shortest calibrated length
    mid = table.at(4.0)
    assert mid["classic"] == 13 and abs(mid["peaknet"] - 0.65) < 1e-9 and abs(mid["peaknet_margin"] - 0.11) < 1e-9
    long = table.at(30.0)
    assert long["classic"] == 26                                # keeps growing at the last slope (0.5 per second)
    assert long["peaknet"] == 0.54 and long["peaknet_margin"] == 0.09   # held above the longest
    # found if clearly similar, or clearly ahead of the runner-up and above the floor
    assert table.peaknet_threshold(10.0, runner_up=0.30) == 0.41
    assert abs(table.peaknet_threshold(10.0, runner_up=0.40) - 0.49) < 1e-9
    assert table.peaknet_threshold(10.0, runner_up=0.60) == 0.54


def test_decision_table_falls_back_to_single_values():
    from anyspeed.service import DecisionTable

    t = DecisionTable({"classic": 9, "peaknet": 0.6}).at(7.0)
    assert t["classic"] == 9 and t["peaknet"] == 0.6
