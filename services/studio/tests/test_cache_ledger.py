"""The cache never regenerates; the ledger holds the cap and the live reserve."""
from __future__ import annotations

import pytest

from studio.cache import ConversionCache, conversion_key
from studio.ledger import BudgetExceeded, Ledger

BASE = dict(audio_sha256="a" * 64, provider="elevenlabs", model="eleven_voice_changer_v2", voice_id="v1", mode="singing", seed=0,
            parameters={"pitch_shift_semitones": 0.0})


def test_the_key_covers_everything_the_contract_lists():
    key = conversion_key(**BASE)
    assert len(key) == 64 and key == conversion_key(**BASE)
    for change in (dict(audio_sha256="b" * 64), dict(provider="local-dsp"), dict(model="other"), dict(voice_id="v2"),
                   dict(mode="speech"), dict(seed=1), dict(parameters={"pitch_shift_semitones": 2.0})):
        assert conversion_key(**{**BASE, **change}) != key, change
    reordered = {**BASE, "parameters": {"b": 1, "a": 2}}
    assert conversion_key(**reordered) == conversion_key(**{**BASE, "parameters": {"a": 2, "b": 1}})


def test_an_entry_is_written_once_and_never_replaced(tmp_path):
    cache = ConversionCache(tmp_path / "cache")
    key = conversion_key(**BASE)
    assert cache.get(key) is None
    first, second = tmp_path / "first.mp3", tmp_path / "second.mp3"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    entry = cache.put(key, first, {"provider": "elevenlabs", "seconds": 1.0})
    assert entry.audio_path.read_bytes() == b"first" and entry.meta["provider"] == "elevenlabs"
    again = cache.put(key, second, {"provider": "elevenlabs", "seconds": 9.0})
    assert again.audio_path.read_bytes() == b"first" and again.meta["seconds"] == 1.0
    assert not list((tmp_path / "cache").rglob(".staging-*"))
    with pytest.raises(ValueError):
        cache.get("../../etc/passwd")


class Clock:
    def __init__(self, now: float = 1_000_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def make(tmp_path, clock=None, **kwargs) -> Ledger:
    defaults = dict(month_cap=1000, live_reserve=300)
    defaults.update(kwargs)
    return Ledger(tmp_path / "ledger.sqlite3", clock=clock or Clock(), **defaults)


def spend(ledger: Ledger, credits: int, *, used: int = 0, limit: int = 10_000, period_end: int | None = 2_000_000, charged="same") -> int:
    call = ledger.reserve("elevenlabs", estimate=credits, used=used, limit=limit, period_end_unix=period_end)
    ledger.close_call(call, status="ok", credits_charged=credits if charged == "same" else charged, balance_after=used + credits)
    return call


def test_the_cap_and_the_reserve_hold(tmp_path):
    ledger = make(tmp_path)                                    # cap 1,000, of which 300 are reserved
    assert ledger.ceiling() == 700
    spend(ledger, 400)
    spend(ledger, 300)
    assert ledger.month_spent("elevenlabs") == 700
    with pytest.raises(BudgetExceeded) as refused:
        ledger.reserve("elevenlabs", estimate=1, used=700, limit=10_000)
    assert "reserved for the presentation" in str(refused.value)
    assert ledger.month_spent("elevenlabs") == 700             # a refusal writes no call
    assert len(ledger.calls()) == 2


def test_presentation_mode_opens_the_reserve_but_never_the_cap(tmp_path):
    ordinary = make(tmp_path)
    spend(ordinary, 700)
    presenting = Ledger(tmp_path / "ledger.sqlite3", month_cap=1000, live_reserve=300, presentation=True, clock=Clock())
    assert presenting.ceiling() == 1000
    spend(presenting, 300)
    assert presenting.month_spent("elevenlabs") == 1000
    with pytest.raises(BudgetExceeded) as refused:
        presenting.reserve("elevenlabs", estimate=1, used=1000, limit=10_000)
    assert "monthly cap" in str(refused.value)


def test_a_call_may_not_cost_more_than_the_account_has_left(tmp_path):
    ledger = make(tmp_path, month_cap=10_000, live_reserve=0)
    with pytest.raises(BudgetExceeded) as refused:
        ledger.reserve("elevenlabs", estimate=300, used=9_800, limit=10_000)
    assert "200 credits left" in str(refused.value)


def test_the_reserve_also_holds_against_spending_made_elsewhere(tmp_path):
    # the Studio has spent nothing, but the account is nearly empty (credits used in the web app, say)
    ledger = make(tmp_path)
    with pytest.raises(BudgetExceeded) as refused:
        ledger.reserve("elevenlabs", estimate=100, used=9_650, limit=10_000)        # would leave 250 < 300
    assert "reserved for the presentation" in str(refused.value)
    ledger.reserve("elevenlabs", estimate=50, used=9_650, limit=10_000)             # leaves exactly 300: allowed


def test_the_month_is_the_accounts_billing_period(tmp_path):
    clock = Clock(1_000_000.0)
    ledger = make(tmp_path, clock=clock)
    spend(ledger, 600, period_end=1_500_000)
    assert ledger.month_spent("elevenlabs") == 600
    clock.now = 1_500_001.0                                    # the period has ended: the credits have reset
    assert ledger.month_spent("elevenlabs") == 0
    spend(ledger, 700, period_end=4_000_000)
    assert ledger.month_spent("elevenlabs") == 700


def test_a_started_or_unmeasured_call_counts_at_its_estimate(tmp_path):
    ledger = make(tmp_path)
    started = ledger.reserve("elevenlabs", estimate=250, used=0, limit=10_000, period_end_unix=2_000_000)
    assert ledger.month_spent("elevenlabs") == 250             # a crash right here still counts
    ledger.close_call(started, status="failed", credits_charged=None, balance_after=None, error="no answer")
    assert ledger.month_spent("elevenlabs") == 250             # the balance could not be read: keep the estimate
    assert ledger.total_charged("elevenlabs") == 0             # but it is not claimed as a measured charge
    measured = ledger.reserve("elevenlabs", estimate=250, used=250, limit=10_000, period_end_unix=2_000_000)
    ledger.close_call(measured, status="ok", credits_charged=287, balance_after=537)
    assert ledger.month_spent("elevenlabs") == 537             # the true cost replaces the estimate
    assert ledger.total_charged("elevenlabs") == 287


def test_accounts_are_kept_apart(tmp_path):
    ledger = make(tmp_path)
    call = ledger.reserve("simulated", estimate=700, used=0, limit=10_000)
    ledger.close_call(call, status="ok", credits_charged=700, balance_after=700)
    assert ledger.month_spent("simulated") == 700
    assert ledger.month_spent("elevenlabs") == 0               # a test server's pretend spending is not the real account's
    spend(ledger, 700)


def test_events_are_kept_for_the_record(tmp_path):
    ledger = make(tmp_path)
    ledger.event("fall_through", code="live_disabled", to="local-dsp")
    assert [e["kind"] for e in ledger.events()] == ["fall_through"]
    assert ledger.events("fall_through")[0]["detail"]["code"] == "live_disabled"


def test_bad_limits_are_refused(tmp_path):
    with pytest.raises(ValueError):
        Ledger(tmp_path / "x.sqlite3", month_cap=100, live_reserve=200)
