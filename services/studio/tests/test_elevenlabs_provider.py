"""The ElevenLabs provider, against the fake server on localhost only."""
from __future__ import annotations

import dataclasses
import logging

import pytest

from studio import audio
from studio.config import Secret
from studio.ledger import BudgetExceeded, Ledger
from studio.personas import PersonaStore
from studio.providers import ElevenLabsClient, ElevenLabsProvider, build_providers
from studio.providers.base import COPYRIGHT, NETWORK, QUOTA, REJECTED, UNAVAILABLE, LiveDisabled, ProviderError
from studio.providers.elevenlabs import Subscription, classify_error

from .conftest import as_real, live
from .fake_elevenlabs import FAKE_KEY


def build(settings, **ledger_kwargs):
    store = PersonaStore(settings.personas_dir)
    limits = dict(month_cap=settings.month_cap, live_reserve=settings.live_reserve, presentation=settings.presentation)
    limits.update(ledger_kwargs)
    ledger = Ledger(settings.ledger_path, **limits)
    provider = as_real(settings, store, ledger)["elevenlabs"]
    return provider, ledger, store


def convert(provider, store, vocal_path, persona="rashed", seed=0):
    with provider.permit():
        return provider.convert(vocal_path, store.get(persona).persona, seed=seed)


# ---------------------------------------------------------------- the documented request

def test_the_request_is_the_documented_one(settings, fake, vocal_path):
    provider, _, store = build(live(settings, fake))
    result = convert(provider, store, vocal_path, seed=42)
    method, path, query, form, filename = fake.requests[1]
    assert (method, path) == ("POST", "/v1/voice-changer/voice-rashed-test")
    assert query == {"output_format": "mp3_44100_128"}                 # the Free plan's output format
    assert form == {"model_id": "eleven_voice_changer_v2", "voice_changer_mode": "singing", "seed": "42"}
    assert filename == "vocal.wav"
    assert (result.provider, result.origin, result.model, result.voice_id, result.seed) == (
        "elevenlabs", "live", "eleven_voice_changer_v2", "voice-rashed-test", 42)
    assert result.audio_path.endswith(".mp3") and abs(audio.duration_of(result.audio_path) - 2.0) < 0.1


def test_optional_fields_are_sent_only_when_they_are_set(settings, fake, vocal_path):
    import json
    path = settings.personas_dir / "rashed" / "voice.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["providers"]["elevenlabs"].update(pitch_shift_semitones=-2, remove_background_noise=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    provider, _, store = build(live(settings, fake))
    convert(provider, store, vocal_path)
    form = fake.requests[1][3]
    assert form["pitch_shift_semitones"] == "-2.0" and form["remove_background_noise"] == "true"


def test_the_balance_is_read_before_and_after_and_the_difference_is_the_cost(settings, fake, vocal_path):
    provider, ledger, store = build(live(settings, fake))
    before = fake.character_count
    result = convert(provider, store, vocal_path)
    assert [r[0] + " " + r[1] for r in fake.requests] == [
        "GET /v1/user/subscription", "POST /v1/voice-changer/voice-rashed-test", "GET /v1/user/subscription"]
    assert result.credits_estimated == 40                              # 2 s at 1,200 credits a minute
    assert result.credits_charged == fake.character_count - before == 46   # what the fake really took: 2 s at 23 a second
    row = ledger.calls()[0]
    assert (row["status"], row["credits_estimated"], row["credits_charged"]) == ("ok", 40, 46)
    assert (row["balance_before"], row["balance_after"]) == (before, before + 46)
    assert row["period_end_unix"] == fake.next_reset_unix and row["persona_id"] == "rashed"


# ---------------------------------------------------------------- the switches

def test_it_is_off_by_default_and_sends_nothing(settings, fake, vocal_path):
    off = dataclasses.replace(settings, elevenlabs_base_url=fake.url, elevenlabs_api_key=Secret(FAKE_KEY))   # everything but the switch
    provider, ledger, store = build(off)
    assert provider.available() is False and "off" in provider.unavailable_reason()
    with pytest.raises(LiveDisabled):
        convert(provider, store, vocal_path)
    with pytest.raises(LiveDisabled):
        provider.subscription()
    assert fake.requests == [] and ledger.calls() == []


def test_without_a_permit_it_sends_nothing_even_when_live(settings, fake, vocal_path):
    provider, ledger, store = build(live(settings, fake))
    with pytest.raises(LiveDisabled) as refused:
        provider.convert(vocal_path, store.get("rashed").persona, seed=0)        # no permit: nobody said allow_live
    assert "allow_live" in str(refused.value)
    assert fake.requests == [] and ledger.calls() == []
    with provider.permit():
        pass
    with pytest.raises(LiveDisabled):                                             # a permit ends with its block
        provider.convert(vocal_path, store.get("rashed").persona, seed=0)
    assert fake.requests == []


def test_with_live_off_a_remote_base_url_is_refused_before_any_socket(settings, vocal_path, blocked):
    remote = dataclasses.replace(settings, elevenlabs_base_url="https://api.elevenlabs.io", elevenlabs_api_key=Secret(FAKE_KEY))
    client = ElevenLabsClient(remote.elevenlabs_base_url, remote.elevenlabs_api_key, live=False)
    assert "live mode is off" in client.target_problem()
    with pytest.raises(LiveDisabled):
        client.subscription()
    with pytest.raises(LiveDisabled):
        client.voice_changer("voice-rashed-test", vocal_path, model_id="eleven_voice_changer_v2", mode="singing", seed=0)
    assert blocked == []                                                          # not even a name lookup was tried


def test_the_key_is_never_sent_to_an_unknown_host(settings, vocal_path, blocked):
    for url in ("https://example.com", "http://api.elevenlabs.io", "https://elevenlabs.io.example.com"):
        client = ElevenLabsClient(url, Secret(FAKE_KEY), live=True)
        with pytest.raises(LiveDisabled):
            client.subscription()
    assert ElevenLabsClient("https://api.elevenlabs.io", Secret(FAKE_KEY), live=True).target_problem() is None
    assert blocked == []


def test_nothing_is_configured_nothing_is_called(settings, vocal_path, blocked):
    on_but_empty = dataclasses.replace(settings, live=True)                       # live, but no base URL and no key
    provider, ledger, store = build(on_but_empty)
    assert "no base URL" in provider.unavailable_reason()
    with pytest.raises(LiveDisabled):
        convert(provider, store, vocal_path)
    no_key = dataclasses.replace(settings, live=True, elevenlabs_base_url="http://127.0.0.1:9")
    provider, ledger, store = build(no_key)
    assert "no API key" in provider.unavailable_reason()
    with pytest.raises(ProviderError):
        convert(provider, store, vocal_path)
    assert blocked == [] and ledger.calls() == []


def test_a_persona_without_a_designed_voice_cannot_be_converted(settings, fake, vocal_path):
    provider, _, store = build(live(settings, fake))
    layan = store.get("layan").persona
    assert provider.signature(layan) is None
    assert provider.readiness(layan) == (False, "no ElevenLabs voice has been designed for this persona yet (voice_id is null)")
    with pytest.raises(ProviderError) as refused:
        convert(provider, store, vocal_path, persona="layan")
    assert refused.value.kind == UNAVAILABLE and fake.requests == []


# ---------------------------------------------------------------- no paid billing

@pytest.mark.parametrize("change, expected", [
    (dict(tier="starter"), "not 'free'"),
    (dict(tier="creator"), "not 'free'"),
    (dict(max_credit_limit_extension=5000), "credit-limit extension"),
    (dict(max_credit_limit_extension="unlimited"), "credit-limit extension"),
    (dict(has_open_invoices=True), "open invoices"),
    (dict(status="free_disabled"), "disabled"),
])
def test_an_account_that_could_be_billed_is_refused_before_any_conversion(settings, fake, vocal_path, change, expected):
    for name, value in change.items():
        setattr(fake, name, value)
    provider, ledger, store = build(live(settings, fake))
    with pytest.raises(ProviderError) as refused:
        convert(provider, store, vocal_path)
    assert refused.value.kind == UNAVAILABLE and expected in refused.value.message
    assert fake.conversions == 0 and ledger.calls() == []            # only the free balance read was made
    assert provider.available() is False and expected in provider.unavailable_reason()


def test_the_subscription_fields_the_studio_reads():
    data = {"tier": "free", "character_count": 300, "character_limit": 10000, "next_character_count_reset_unix": 1800000000,
            "max_credit_limit_extension": 0, "status": "free", "has_open_invoices": False, "current_overage": {"amount": "0", "currency": "usd"}}
    subscription = Subscription.from_json(data)
    assert (subscription.remaining, subscription.next_reset_unix, subscription.billing_refusal()) == (9700, 1800000000, None)
    assert "overage" in Subscription.from_json({**data, "current_overage": {"amount": "1.20", "currency": "usd"}}).billing_refusal()
    assert "extension" in Subscription.from_json({**data, "max_character_limit_extension": 10000}).billing_refusal()
    assert Subscription.from_json({**data, "tier": "Free"}).billing_refusal() is None
    for broken in ({}, {"tier": "free"}, [], "free"):
        with pytest.raises(ProviderError):
            Subscription.from_json(broken)


# ---------------------------------------------------------------- the ledger gate

def test_the_ledger_stops_a_call_before_it_is_sent(settings, fake, vocal_path):
    provider, ledger, store = build(live(settings, fake), month_cap=60, live_reserve=0)
    convert(provider, store, vocal_path, seed=1)                      # estimated 40, charged 46
    with pytest.raises(BudgetExceeded):
        convert(provider, store, vocal_path, seed=2)                  # 46 + 40 > 60
    assert fake.conversions == 1 and len(ledger.calls()) == 1


def test_an_empty_account_is_not_called(settings, fake, vocal_path):
    fake.character_count = fake.character_limit - 30                  # 30 credits left, the call is estimated at 40
    provider, ledger, store = build(live(settings, fake), month_cap=10_000, live_reserve=0)
    with pytest.raises(BudgetExceeded):
        convert(provider, store, vocal_path)
    assert fake.conversions == 0


# ---------------------------------------------------------------- failures

@pytest.mark.parametrize("failure, kind", [
    ("copyright", COPYRIGHT), ("quota", QUOTA), ("busy", UNAVAILABLE), ("server", NETWORK), ("plan", UNAVAILABLE),
    ("validation", REJECTED), ("garbage", REJECTED),
])
def test_each_failure_is_recognised_and_still_accounted_for(settings, fake, vocal_path, failure, kind):
    fake.fail = failure
    fake.charge_on_failure = True                                     # whether ElevenLabs bills a failed call is not documented
    before = fake.character_count
    provider, ledger, store = build(live(settings, fake))
    with pytest.raises(ProviderError) as failed:
        convert(provider, store, vocal_path)
    assert failed.value.kind == kind
    row = ledger.calls()[0]
    assert row["status"] == "failed" and row["error"]
    assert row["credits_charged"] == fake.character_count - before   # whatever was taken is in the ledger, exactly
    assert fake.conversions == 1                                      # and the call was not retried


def test_an_unknown_voice_is_reported_as_unavailable(settings, fake, vocal_path):
    import json
    path = settings.personas_dir / "rashed" / "voice.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["providers"]["elevenlabs"]["voice_id"] = "voice-that-was-deleted"
    path.write_text(json.dumps(data), encoding="utf-8")
    provider, ledger, store = build(live(settings, fake))
    with pytest.raises(ProviderError) as failed:
        convert(provider, store, vocal_path)
    assert failed.value.kind == UNAVAILABLE and ledger.calls()[0]["credits_charged"] == 0


def test_a_call_that_times_out_is_recorded_at_what_it_really_cost(settings, fake, vocal_path):
    fake.fail, fake.hang_s = "hang", 1.0                              # the fake charges, then does not answer in time
    before = fake.character_count
    provider, ledger, store = build(live(settings, fake, timeout=0.3))
    with pytest.raises(ProviderError) as failed:
        convert(provider, store, vocal_path)
    assert failed.value.kind == NETWORK
    row = ledger.calls()[0]
    assert row["status"] == "failed" and row["credits_charged"] == fake.character_count - before == 46


def test_when_the_balance_cannot_be_read_afterwards_the_estimate_stands(settings, fake, vocal_path):
    fake.fail_subscription_after = 1                                  # the read before works, the read after fails
    provider, ledger, store = build(live(settings, fake))
    result = convert(provider, store, vocal_path)
    assert result.origin == "live" and result.credits_charged is None    # unknown, and said to be unknown
    row = ledger.calls()[0]
    assert row["status"] == "ok" and row["credits_charged"] is None and row["balance_after"] is None
    assert ledger.month_spent("elevenlabs") == 40                     # counted at the estimate until it is known


def test_when_the_server_cannot_be_reached_nothing_is_reserved(settings, fake, vocal_path):
    unreachable = dataclasses.replace(live(settings, fake), elevenlabs_base_url="http://127.0.0.1:9")    # nothing listens there
    provider, ledger, store = build(unreachable)
    with pytest.raises(ProviderError) as failed:
        convert(provider, store, vocal_path)
    assert failed.value.kind == NETWORK and ledger.calls() == []


def test_a_wrong_key_is_reported_and_costs_nothing(settings, fake, vocal_path):
    wrong = dataclasses.replace(live(settings, fake), elevenlabs_api_key=Secret("some-other-placeholder"))
    provider, ledger, store = build(wrong)
    with pytest.raises(ProviderError) as failed:
        convert(provider, store, vocal_path)
    assert failed.value.kind == UNAVAILABLE and fake.conversions == 0 and ledger.calls() == []


@pytest.mark.parametrize("status, text, kind", [
    (400, '{"detail": {"status": "copyrighted_material_detected", "message": "x"}}', COPYRIGHT),
    (400, '{"status": "copyrighted_material_detected"}', COPYRIGHT),                      # another shape
    (400, 'copyrighted_material_detected', COPYRIGHT),                                    # not even JSON
    (401, '{"detail": {"status": "quota_exceeded", "message": "x"}}', QUOTA),
    (401, '{"detail": {"status": "invalid_api_key"}}', UNAVAILABLE),
    (402, '{"detail": {"status": "paid_plan_required"}}', UNAVAILABLE),
    (403, '{"detail": {"status": "missing_permissions"}}', UNAVAILABLE),
    (404, '{"detail": {"status": "voice_not_found"}}', UNAVAILABLE),
    (422, '{"detail": [{"loc": ["body", "model_id"], "msg": "Field required", "type": "missing"}]}', REJECTED),
    (429, '{"detail": {"status": "too_many_concurrent_requests"}}', UNAVAILABLE),      # busy is not "out of credits"
    (429, '', UNAVAILABLE),
    (402, '{"detail": {"type": "payment_required", "code": "insufficient_credits", "status": "insufficient_credits"}}', QUOTA),
    (403, '{"detail": {"type": "authorization_error", "code": "insufficient_permissions"}}', UNAVAILABLE),
    (400, '{"detail": {"code": "invalid_audio", "message": "The audio matches copyrighted material."}}', COPYRIGHT),
    (403, '{"detail": {"message": "Unusual activity detected. Free Tier usage disabled."}}', UNAVAILABLE),
    (302, '', REJECTED),
    (500, '<html>oops</html>', NETWORK),
    (503, '', NETWORK),
    (418, '', REJECTED),
])
def test_error_bodies_are_read_without_trusting_their_shape(status, text, kind):
    assert classify_error(status, text).kind == kind


# ---------------------------------------------------------------- the key stays out of sight

def test_the_key_never_reaches_a_log_or_a_message(settings, fake, vocal_path, caplog):
    caplog.set_level(logging.DEBUG)
    provider, ledger, store = build(live(settings, fake))
    convert(provider, store, vocal_path)
    fake.fail = "quota"
    with pytest.raises(ProviderError) as failed:
        convert(provider, store, vocal_path, seed=5)
    haystack = caplog.text + str(failed.value) + repr(provider.__dict__) + repr(ledger.calls()) + repr(ledger.events())
    assert FAKE_KEY not in haystack
    assert any(r[0] == "POST" for r in fake.requests)                 # and yet the calls did carry it


def test_built_from_settings_a_local_server_is_a_test_server(settings, fake):
    store = PersonaStore(settings.personas_dir)
    ledger = Ledger(settings.ledger_path, month_cap=10, live_reserve=0)
    provider = build_providers(live(settings, fake), store, ledger)["elevenlabs"]
    assert provider.simulated is True and provider.account == "simulated"
    assert provider.signature(store.get("rashed").persona).parameters["endpoint"] == "simulated"
    real = as_real(live(settings, fake), store, ledger)["elevenlabs"]
    assert real.simulated is False and real.account == "elevenlabs"
    assert real.signature(store.get("rashed").persona).parameters["endpoint"] == "elevenlabs"
