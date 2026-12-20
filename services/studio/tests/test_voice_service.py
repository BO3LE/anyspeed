"""The credit-safety rules of the contract's section 6, one test (or more) per rule."""
from __future__ import annotations

import dataclasses

import pytest

from studio import audio
from studio.cache import ConversionCache
from studio.config import Secret
from studio.errors import StudioError
from studio.ledger import Ledger
from studio.personas import PersonaStore
from studio.providers import build_providers
from studio.voice import VoiceService

from .conftest import as_real, live
from .fake_elevenlabs import FAKE_KEY


class Stack:
    def __init__(self, settings, factory=as_real):
        self.settings = settings
        self.store = PersonaStore(settings.personas_dir)
        self.ledger = Ledger(settings.ledger_path, month_cap=settings.month_cap, live_reserve=settings.live_reserve,
                             presentation=settings.presentation)
        self.service = VoiceService(factory(settings, self.store, self.ledger), ConversionCache(settings.cache_dir), self.ledger)

    def convert(self, vocal_path, persona="rashed", **kwargs):
        return self.service.convert(vocal_path, self.store.get(persona).persona, **kwargs)

    def plan(self, persona="rashed", **kwargs):
        return self.service.plan(self.store.get(persona).persona, **kwargs)


def other_vocal(tmp_path, sample, name="other.wav", start=3.0) -> str:
    path = tmp_path / name
    audio.write_wav(path, sample[int(start * audio.SR): int((start + 2.0) * audio.SR)])
    return str(path)


# ---------------------------------------------------------------- nothing is spent by default

def test_by_default_nothing_can_reach_the_provider(settings, fake, vocal_path):
    """Live mode is off unless it is switched on, whatever the request says."""
    configured = dataclasses.replace(settings, elevenlabs_base_url=fake.url, elevenlabs_api_key=Secret(FAKE_KEY))   # all but the switch
    stack = Stack(configured)
    outcome = stack.convert(vocal_path, allow_live=True)                 # "auto": falls through
    assert (outcome.conversion.provider, outcome.conversion.origin) == ("local-dsp", "local")
    assert outcome.fallback.code == "live_disabled"
    with pytest.raises(StudioError) as refused:
        stack.convert(vocal_path, provider="elevenlabs", allow_live=True)
    assert refused.value.code == "live_disabled"
    assert fake.requests == [] and stack.ledger.calls() == []            # not even the balance was read


def test_a_request_without_allow_live_never_reaches_the_provider(settings, fake, vocal_path):
    stack = Stack(live(settings, fake))                                  # live mode on, everything configured
    outcome = stack.convert(vocal_path)                                  # allow_live defaults to False
    assert (outcome.conversion.provider, outcome.conversion.origin) == ("local-dsp", "local")
    assert outcome.fallback.code == "live_disabled" and "allow_live" in outcome.fallback.message
    with pytest.raises(StudioError) as refused:
        stack.convert(vocal_path, provider="elevenlabs", allow_live=False)
    assert refused.value.code == "live_disabled"
    assert fake.requests == [] and stack.ledger.calls() == []
    assert stack.convert(vocal_path, allow_live=True).conversion.origin == "live"    # and with consent it goes through


# ---------------------------------------------------------------- never regenerate

def test_an_identical_request_makes_no_second_provider_call(settings, fake, vocal_path, tmp_path, sample):
    stack = Stack(live(settings, fake))
    first = stack.convert(vocal_path, allow_live=True, seed=3)
    assert first.conversion.origin == "live" and fake.conversions == 1
    calls_after_first = len(fake.requests)
    second = stack.convert(vocal_path, allow_live=True, seed=3)
    assert second.conversion.origin == "cached" and second.conversion.provider == "elevenlabs"
    assert (second.conversion.credits_estimated, second.conversion.credits_charged) == (0, 0)
    assert second.conversion.cache_key == first.conversion.cache_key
    assert second.conversion.audio_path == first.conversion.audio_path
    assert fake.conversions == 1 and len(fake.requests) == calls_after_first        # no call of any kind
    assert len(stack.ledger.calls()) == 1
    # the same audio in another file is still the same request
    twin = tmp_path / "twin.wav"
    twin.write_bytes(open(vocal_path, "rb").read())
    assert stack.convert(str(twin), allow_live=True, seed=3).conversion.origin == "cached"
    assert fake.conversions == 1
    # anything that changes the result is a new request: the seed, the persona, the audio
    assert stack.convert(vocal_path, allow_live=True, seed=4).conversion.origin == "live"
    assert stack.convert(vocal_path, persona="nova", allow_live=True, seed=3).conversion.origin == "live"
    assert stack.convert(other_vocal(tmp_path, sample), allow_live=True, seed=3).conversion.origin == "live"
    assert fake.conversions == 4


def test_the_cache_serves_without_consent_and_with_live_mode_off(settings, fake, vocal_path):
    """A rehearsal with the network off: what was converted earlier still plays, labelled cached."""
    Stack(live(settings, fake)).convert(vocal_path, allow_live=True)
    assert fake.conversions == 1
    fake.requests.clear()
    offline = Stack(settings)                                            # the defaults again: live off, no URL, no key
    for kwargs in (dict(), dict(provider="elevenlabs"), dict(provider="elevenlabs", allow_live=True)):
        result = offline.convert(vocal_path, **kwargs).conversion
        assert (result.provider, result.origin, result.credits_charged) == ("elevenlabs", "cached", 0)
    assert fake.requests == []


def test_local_results_are_cached_too_but_never_called_cached(settings, vocal_path):
    stack = Stack(settings)
    first = stack.convert(vocal_path, provider="local-dsp").conversion
    second = stack.convert(vocal_path, provider="local-dsp").conversion
    assert first.audio_path == second.audio_path
    assert (second.provider, second.origin) == ("local-dsp", "local")    # `cached` is reserved for ElevenLabs
    mock = stack.convert(vocal_path, provider="mock").conversion
    assert (mock.provider, mock.origin) == ("mock", "mock")
    assert stack.convert(vocal_path, provider="mock").conversion.origin == "mock"


# ---------------------------------------------------------------- hard limits

def test_the_monthly_cap_holds(settings, fake, vocal_path):
    stack = Stack(live(settings, fake, month_cap=100, live_reserve=0))
    for seed in (1, 2):                                                  # 46 credits each, as the fake charges
        assert stack.convert(vocal_path, allow_live=True, seed=seed).conversion.origin == "live"
    assert stack.ledger.month_spent("elevenlabs") == 92
    outcome = stack.convert(vocal_path, allow_live=True, seed=3)         # 92 + 40 > 100
    assert outcome.conversion.origin == "local" and outcome.fallback.code == "budget_exceeded"
    with pytest.raises(StudioError) as refused:
        stack.convert(vocal_path, provider="elevenlabs", allow_live=True, seed=3)
    assert refused.value.code == "budget_exceeded" and "monthly cap" in refused.value.message
    assert fake.conversions == 2 and stack.ledger.month_spent("elevenlabs") == 92


def test_the_live_reserve_holds_until_presentation_mode(settings, fake, vocal_path):
    ordinary = Stack(live(settings, fake, month_cap=200, live_reserve=110))      # 90 may be spent outside the presentation
    assert ordinary.convert(vocal_path, allow_live=True, seed=1).conversion.origin == "live"
    assert ordinary.convert(vocal_path, allow_live=True, seed=2).conversion.origin == "live"     # 46 + 40 <= 90
    blocked_call = ordinary.convert(vocal_path, allow_live=True, seed=3)          # 92 + 40 > 90
    assert blocked_call.conversion.origin == "local" and "reserved for the presentation" in blocked_call.fallback.message
    assert fake.conversions == 2
    presenting = Stack(live(settings, fake, month_cap=200, live_reserve=110, presentation=True))
    assert presenting.convert(vocal_path, allow_live=True, seed=3).conversion.origin == "live"   # the reserve is for this
    assert presenting.convert(vocal_path, allow_live=True, seed=4).conversion.origin == "live"   # 138 + 40 <= 200
    assert presenting.convert(vocal_path, allow_live=True, seed=5).conversion.origin == "local"  # 184 + 40 > 200: the cap
    assert fake.conversions == 4 and presenting.ledger.month_spent("elevenlabs") == 184


def test_the_reserve_also_guards_the_accounts_own_balance(settings, fake, vocal_path):
    fake.character_count = fake.character_limit - 1830                   # 1,830 left; the default reserve is 1,800
    stack = Stack(live(settings, fake))
    outcome = stack.convert(vocal_path, allow_live=True)                 # would leave 1,790
    assert outcome.conversion.origin == "local" and outcome.fallback.code == "budget_exceeded"
    assert fake.conversions == 0


# ---------------------------------------------------------------- true cost

def test_the_ledger_equals_the_accounts_balance_change_exactly(settings, fake, vocal_path, tmp_path, sample):
    start = fake.character_count
    stack = Stack(live(settings, fake, month_cap=10_000, live_reserve=0))
    longer = tmp_path / "longer.wav"
    audio.write_wav(longer, sample[: int(3.7 * audio.SR)])               # a length the two rates round differently
    stack.convert(vocal_path, allow_live=True, seed=1)
    stack.convert(str(longer), allow_live=True, seed=1)
    stack.convert(vocal_path, persona="nova", allow_live=True, seed=9)
    stack.convert(vocal_path, allow_live=True, seed=1)                   # cached: free
    fake.fail, fake.charge_on_failure = "quota", True                    # a failed call that was billed anyway
    assert stack.convert(vocal_path, allow_live=True, seed=2).conversion.origin == "local"
    fake.fail, fake.charge_on_failure = "copyright", False               # and a failed call that was not
    assert stack.convert(vocal_path, allow_live=True, seed=3).conversion.origin == "local"
    rows = stack.ledger.calls()
    assert len(rows) == 5 == fake.conversions
    assert all(row["credits_charged"] is not None for row in rows)
    assert stack.ledger.total_charged("elevenlabs") == fake.character_count - start
    assert stack.ledger.month_spent("elevenlabs") == fake.character_count - start
    estimates = sum(row["credits_estimated"] for row in rows)
    assert estimates != fake.character_count - start                     # so it was measured, not estimated
    assert rows[-1]["balance_after"] == fake.character_count


# ---------------------------------------------------------------- fallback

@pytest.mark.parametrize("failure, code", [
    ("quota", "budget_exceeded"), ("copyright", "copyrighted_material"), ("server", "provider_unavailable"),
    ("busy", "provider_unavailable"), ("plan", "provider_unavailable"), ("garbage", "provider_unavailable"),
])
def test_a_provider_failure_falls_through_to_the_local_provider(settings, fake, vocal_path, failure, code):
    fake.fail = failure
    stack = Stack(live(settings, fake))
    outcome = stack.convert(vocal_path, allow_live=True)                 # "auto"
    assert (outcome.conversion.provider, outcome.conversion.origin) == ("local-dsp", "local")
    assert outcome.fallback.code == code and outcome.fallback.provider == "elevenlabs"
    assert stack.ledger.events("fall_through")[0]["detail"]["code"] == code
    with pytest.raises(StudioError) as failed:                           # naming the provider is strict
        stack.convert(vocal_path, provider="elevenlabs", allow_live=True, seed=1)
    assert failed.value.code == code
    assert stack.convert(vocal_path, allow_live=True).conversion.origin == "local"      # a failure is never cached as ElevenLabs
    assert fake.conversions == 3


def test_a_network_failure_falls_through(settings, fake, vocal_path):
    down = dataclasses.replace(live(settings, fake), elevenlabs_base_url="http://127.0.0.1:9")       # nothing listens there
    stack = Stack(down)
    outcome = stack.convert(vocal_path, allow_live=True)
    assert outcome.conversion.origin == "local" and outcome.fallback.code == "provider_unavailable"
    with pytest.raises(StudioError) as failed:
        stack.convert(vocal_path, provider="elevenlabs", allow_live=True)
    assert failed.value.code == "provider_unavailable"


def test_a_timeout_falls_through(settings, fake, vocal_path):
    fake.fail, fake.hang_s = "hang", 1.0
    stack = Stack(live(settings, fake, timeout=0.3))
    outcome = stack.convert(vocal_path, allow_live=True)
    assert outcome.conversion.origin == "local" and outcome.fallback.code == "provider_unavailable"


def test_a_paid_account_falls_through_and_is_never_converted_on(settings, fake, vocal_path):
    fake.tier = "starter"
    stack = Stack(live(settings, fake))
    outcome = stack.convert(vocal_path, allow_live=True)
    assert outcome.conversion.origin == "local" and "not 'free'" in outcome.fallback.message
    assert fake.conversions == 0


def test_an_undesigned_persona_falls_through(settings, fake, vocal_path):
    stack = Stack(live(settings, fake))
    outcome = stack.convert(vocal_path, persona="layan", allow_live=True)
    assert outcome.conversion.origin == "local" and outcome.fallback.code == "provider_unavailable"
    assert fake.requests == []


def test_a_provider_that_is_not_installed_is_refused_by_name(settings, vocal_path):
    stack = Stack(settings)
    with pytest.raises(StudioError) as refused:
        stack.convert(vocal_path, provider="seed-vc")
    assert refused.value.code == "provider_unavailable"
    with pytest.raises(StudioError) as refused:
        stack.convert(vocal_path, provider="some-cloud")
    assert refused.value.code == "bad_request"


# ---------------------------------------------------------------- honest labels

def test_every_result_says_where_it_came_from(settings, fake, vocal_path):
    stack = Stack(live(settings, fake))
    labels = {
        "live": stack.convert(vocal_path, allow_live=True).conversion,
        "cached": stack.convert(vocal_path, allow_live=True).conversion,
        "local": stack.convert(vocal_path, provider="local-dsp").conversion,
        "mock": stack.convert(vocal_path, provider="mock").conversion,
    }
    assert {origin: c.origin for origin, c in labels.items()} == {o: o for o in labels}
    assert {origin: c.provider for origin, c in labels.items()} == {
        "live": "elevenlabs", "cached": "elevenlabs", "local": "local-dsp", "mock": "mock"}


def test_a_local_test_server_can_never_produce_a_live_label(settings, fake, vocal_path):
    """Configured through settings alone, a server on this machine is development data: `mock`, on its own ledger account."""
    stack = Stack(live(settings, fake), factory=build_providers)
    first = stack.convert(vocal_path, allow_live=True).conversion
    assert (first.provider, first.origin) == ("mock", "mock") and fake.conversions == 1
    second = stack.convert(vocal_path, allow_live=True).conversion
    assert (second.provider, second.origin) == ("mock", "mock") and fake.conversions == 1      # cached, still mock
    assert stack.ledger.month_spent("simulated") == 46 and stack.ledger.month_spent("elevenlabs") == 0
    # and what it left in the cache is never served as the real thing
    real = Stack(live(settings, fake), factory=as_real)
    assert real.convert(vocal_path, allow_live=True).conversion.origin == "live"
    assert fake.conversions == 2


# ---------------------------------------------------------------- estimates

def test_an_estimate_converts_nothing(settings, fake, vocal_path):
    stack = Stack(live(settings, fake))
    plan = stack.plan(seconds=15.0, vocal_path=vocal_path)
    assert (plan.provider, plan.credits, plan.cached, plan.allowed, plan.reason) == ("elevenlabs", 300, False, True, None)
    assert fake.conversions == 0 and stack.ledger.calls() == []
    stack.convert(vocal_path, allow_live=True)
    cached = stack.plan(seconds=2.0, vocal_path=vocal_path)
    assert (cached.credits, cached.cached, cached.allowed) == (0, True, True)
    assert fake.conversions == 1


def test_an_estimate_says_what_would_happen_and_why(settings, fake, vocal_path):
    off = Stack(settings)
    auto = off.plan(seconds=15.0)
    assert (auto.provider, auto.credits, auto.allowed) == ("local-dsp", 0, True) and "live_disabled" in auto.reason
    strict = off.plan(seconds=15.0, provider="elevenlabs")
    assert (strict.provider, strict.credits, strict.allowed) == ("elevenlabs", 300, False) and "switched off" in strict.reason
    assert off.plan(seconds=15.0, provider="mock").allowed is True
    assert off.plan(seconds=15.0, provider="seed-vc").allowed is False
    capped = Stack(live(settings, fake, month_cap=200, live_reserve=0))
    refused = capped.plan(seconds=15.0, provider="elevenlabs")
    assert refused.allowed is False and "monthly cap" in refused.reason
    assert capped.plan(seconds=15.0).provider == "local-dsp"
    assert capped.plan(seconds=5.0, provider="elevenlabs").allowed is True        # 100 credits fit under 200
    no_consent = capped.plan(seconds=5.0, provider="elevenlabs", allow_live=False)
    assert no_consent.allowed is False and "allow_live" in no_consent.reason
    assert fake.conversions == 0
