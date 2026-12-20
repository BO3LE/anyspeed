"""Every way a call to ElevenLabs can go wrong, driven through the Studio's HTTP API.

Nothing here talks to ElevenLabs. Each scenario scripts the fake server on 127.0.0.1
(``fake_elevenlabs.py``) with one failure: an error ElevenLabs documents (in its current and its
older error format), a transport failure, a "success" that is not audio, or an account that may
not be used. The identifiers and statuses come from ElevenLabs' public error reference and help
pages, read on 20 December 2026; where a scenario rests on an assumption its comment says so.

For every scenario the same performance is asked for twice, and the test checks that

1. with ``provider: "auto"`` it is still made, sung with the local voice, and says in a warning
   why ElevenLabs was not used;
2. with ``provider: "elevenlabs"`` it fails with the contract's error code for that reason;
3. the voice changer was called at most once per request: a POST is never repeated;
4. the ledger holds exactly what the account was charged, including for a call that failed;
5. neither the API key nor free text from the provider's answer reaches a response or a file;
6. once the fault is gone the same request is converted: a failure is never cached.

That no request leaves this machine is checked for every test by ``conftest.py``.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import httpx
import pytest

from studio.app import create_app

from .conftest import as_real, live
from .fake_elevenlabs import FAKE_KEY, error_body
from .serving import Served

MARK = "zz-text-from-the-provider-zz"          # in every scripted message; must never be passed on
SECONDS = 1.0
ESTIMATE = 20                                  # 1 s at the planning rate of 1,200 credits a minute
ELSEWHERE = "http://203.0.113.9/v1/voice-changer/elsewhere"      # a documentation address; the guard fails the test if it is contacted


def cur(status: int, code: str, message: str = "The request failed.", type_: str = "invalid_request"):
    return status, error_body(code, f"{message} {MARK}", fmt="current", type_=type_)


def old(status: int, code: str, message: str = "The request failed."):
    return status, error_body(code, f"{message} {MARK}", fmt="legacy")


@dataclass(frozen=True)
class Scenario:
    id: str
    code: str                       # the Studio's error code for it
    post: object = None             # what the voice changer answers
    account: object = None          # what the subscription read answers
    attrs: tuple = ()               # other attributes of the fake account
    posts: int = 1                  # voice-changer calls each request may cause
    ledger: str = "measured"        # "measured": the ledger equals the balance change; "nothing": no call was recorded
    timeout: float = 20.0
    base_url: str | None = None
    says: str = ""                  # a fragment the message must contain


def before_sending(id: str, code: str = "provider_unavailable", **kwargs) -> Scenario:
    """A failure found before anything is sent to the voice changer: no POST, nothing reserved."""
    return Scenario(id, code, posts=0, ledger="nothing", **kwargs)


SCENARIOS = [
    # ---- the key and its permissions (documented: 401 invalid_api_key, missing_api_key, unauthorized; 403 insufficient_permissions)
    before_sending("key-invalid", account=cur(401, "invalid_api_key", type_="authentication_error"), says="API key"),
    before_sending("key-invalid-older-format", account=old(401, "invalid_api_key"), says="API key"),
    before_sending("key-missing", account=cur(401, "missing_api_key", type_="authentication_error"), says="API key"),
    before_sending("key-expired", account=cur(401, "unauthorized", type_="authentication_error"), says="API key"),
    before_sending("key-may-not-read-the-account", account=cur(403, "insufficient_permissions", type_="authorization_error"), says="permission"),
    Scenario("key-may-not-convert", "provider_unavailable", post=cur(403, "insufficient_permissions", type_="authorization_error"), says="permission"),
    # assumption: the older name and status of the same refusal are not on a page that could be read
    Scenario("key-may-not-convert-older-format", "provider_unavailable", post=old(401, "missing_permissions"), says="permission"),
    before_sending("key-used-from-an-address-it-is-not-allowed-from", account=cur(403, "forbidden", type_="authorization_error")),

    # ---- credits (documented: 402 insufficient_credits; older format quota_exceeded)
    Scenario("credits-insufficient", "budget_exceeded", post=cur(402, "insufficient_credits", type_="payment_required"), says="credits"),
    Scenario("credits-quota-exceeded-older-format", "budget_exceeded", post=old(401, "quota_exceeded"), says="credits"),
    Scenario("credits-all-used-on-the-account", "budget_exceeded", attrs=(("character_count", 10000),), posts=0),

    # ---- the plan and the account (documented: 403 feature_not_available, subscription_required, voice_access_denied, model_access_denied)
    Scenario("plan-feature-not-available", "provider_unavailable", post=cur(403, "feature_not_available", type_="authorization_error")),
    Scenario("plan-subscription-required", "provider_unavailable", post=cur(403, "subscription_required", type_="authorization_error")),
    Scenario("plan-voice-access-denied", "provider_unavailable", post=cur(403, "voice_access_denied", type_="authorization_error")),
    Scenario("plan-model-access-denied", "provider_unavailable", post=cur(403, "model_access_denied", type_="authorization_error")),
    Scenario("plan-payment-required-without-a-reason", "provider_unavailable", post=(402, {})),
    before_sending("account-on-a-paid-tier", attrs=(("tier", "creator"),), says="tier"),
    before_sending("account-with-usage-based-billing", attrs=(("max_credit_limit_extension", 5000),), says="billing"),
    before_sending("account-with-open-invoices", attrs=(("has_open_invoices", True),), says="invoices"),
    before_sending("account-disabled", attrs=(("status", "free_disabled"),), says="disabled"),
    # documented as a message; its status and identifier are not, so both forms are assumptions
    Scenario("free-tier-disabled-for-unusual-activity", "provider_unavailable",
             post=old(401, "detected_unusual_activity", "Unusual activity detected. Free Tier usage disabled."), says="unusual activity"),
    Scenario("free-tier-disabled-message-only", "provider_unavailable",
             post=(403, {"detail": {"message": f"Unusual activity detected. Free Tier usage disabled. {MARK}"}}), says="unusual activity"),

    # ---- copyrighted audio (documented: a 400 with the status copyrighted_material_detected; the body is not shown)
    Scenario("copyright-with-the-documented-identifier", "copyrighted_material", post=old(400, "copyrighted_material_detected"), says="copyrighted"),
    Scenario("copyright-said-only-in-the-message", "copyrighted_material",
             post=cur(400, "invalid_audio", "The audio matches copyrighted material."), says="copyrighted"),
    Scenario("copyright-as-plain-text", "copyrighted_material", post=(400, f"The uploaded audio matches copyrighted material. {MARK}"), says="copyrighted"),

    # ---- things that are not there (documented: 404 voice_not_found, model_not_found)
    Scenario("voice-not-found", "provider_unavailable", post=cur(404, "voice_not_found", type_="not_found"), says="voice"),
    Scenario("voice-not-found-older-format", "provider_unavailable", post=old(404, "voice_not_found"), says="voice"),
    Scenario("model-not-found", "provider_unavailable", post=cur(404, "model_not_found", type_="not_found"), says="model"),
    Scenario("endpoint-gone", "provider_unavailable", post=(404, f"<html>Not Found {MARK}</html>")),

    # ---- a request ElevenLabs will not take (documented 400 codes, the 422 list, 409 conflict)
    *[Scenario(f"rejected-{code.replace('_', '-')}", "provider_unavailable", post=cur(400, code, type_="validation_error"), says=code)
      for code in ("invalid_parameters", "invalid_voice_id", "unsupported_model", "invalid_audio", "invalid_audio_format",
                   "invalid_output_format", "audio_too_long", "audio_too_short", "invalid_file_type", "request_too_large")],
    Scenario("rejected-422-field-errors", "provider_unavailable",
             post=(422, {"detail": [{"loc": ["body", "model_id"], "msg": f"Field required {MARK}", "type": "missing"}]}), says="HTTP 422"),
    Scenario("rejected-409-conflict", "provider_unavailable", post=cur(409, "conflict", type_="conflict"), says="conflict"),
    Scenario("rejected-older-format", "provider_unavailable", post=old(400, "max_character_limit_exceeded"), says="max_character_limit_exceeded"),

    # ---- busy (documented: 429 rate_limit_exceeded, concurrent_limit_exceeded, system_busy; older too_many_concurrent_requests)
    Scenario("busy-rate-limit", "provider_unavailable", post=cur(429, "rate_limit_exceeded", type_="rate_limit_error"), says="not repeated"),
    Scenario("busy-too-many-at-once", "provider_unavailable", post=cur(429, "concurrent_limit_exceeded", type_="rate_limit_error"), says="not repeated"),
    Scenario("busy-system", "provider_unavailable", post=cur(429, "system_busy", type_="rate_limit_error"), says="not repeated"),
    Scenario("busy-older-format", "provider_unavailable", post=old(429, "too_many_concurrent_requests"), says="not repeated"),
    Scenario("busy-with-an-empty-body", "provider_unavailable", post=(429, ""), says="not repeated"),

    # ---- ElevenLabs is down (documented: 500 internal_error; 503 service_unavailable, maintenance)
    Scenario("server-error", "provider_unavailable", post=cur(500, "internal_error", type_="internal_error"), says="server error"),
    Scenario("server-unavailable", "provider_unavailable", post=cur(503, "service_unavailable", type_="internal_error"), says="server error"),
    Scenario("server-maintenance", "provider_unavailable", post=cur(503, "maintenance", type_="internal_error"), says="server error"),
    Scenario("gateway-error-page", "provider_unavailable", post=(502, f"<html><body>Bad Gateway {MARK}</body></html>"), says="server error"),
    Scenario("gateway-timeout-with-an-empty-body", "provider_unavailable", post=(504, ""), says="server error"),

    # ---- the connection
    Scenario("no-answer-in-time", "provider_unavailable", post="hang", attrs=(("hang_s", 1.0),), timeout=0.4, says="timed out"),
    Scenario("connection-cut-during-the-answer", "provider_unavailable", post="truncated", says="could not be reached"),
    before_sending("nothing-listening", base_url="http://127.0.0.1:9", says="could not be reached"),
    before_sending("account-read-gets-no-answer-in-time", account="hang", attrs=(("hang_s", 1.0),), timeout=0.4, says="timed out"),
    Scenario("redirect-is-not-followed", "provider_unavailable", post=("redirect", ELSEWHERE), says="redirect"),
    before_sending("account-read-redirect-is-not-followed", account=("redirect", ELSEWHERE), says="redirect"),

    # ---- a 200 that is not a conversion (the fake has charged for it, as a real conversion would be)
    Scenario("ok-with-no-body", "provider_unavailable", post=(200, b""), says="no audio"),
    Scenario("ok-with-bytes-that-are-not-audio", "provider_unavailable", post=(200, b"this is not audio"), says="could not be read as audio"),
    Scenario("ok-with-an-error-document", "provider_unavailable", post=(200, {"detail": {"status": "ok", "message": MARK}}), says="instead of audio"),
    Scenario("ok-with-a-web-page", "provider_unavailable", post=(200, f"<html>Sign in {MARK}</html>"), says="instead of audio"),

    # ---- the account cannot be read, so nothing may be sent
    before_sending("account-read-server-error", account=cur(500, "internal_error", type_="internal_error"), says="server error"),
    before_sending("account-read-busy", account=cur(429, "rate_limit_exceeded", type_="rate_limit_error"), says="not repeated"),
    before_sending("account-read-is-a-web-page", account=(200, f"<html>Maintenance {MARK}</html>"), says="not JSON"),
    before_sending("account-read-lacks-the-balance", account=(200, {"tier": "free"}), says="lacks"),
    before_sending("account-read-is-not-an-object", account=(200, ["free", 0, 10000]), says="not an object"),
]

assert len({s.id for s in SCENARIOS}) == len(SCENARIOS)


class Run:
    """One Studio, live against the fake server, and the client talking to it."""

    def __init__(self, settings, fake, scenario: Scenario | None = None):
        self.fake = fake
        self.settings = live(settings, fake, timeout=scenario.timeout if scenario else 20.0)
        if scenario is not None and scenario.base_url:
            self.settings = dataclasses.replace(self.settings, elevenlabs_base_url=scenario.base_url)
        self.app = create_app(self.settings, provider_factory=as_real)
        self.ledger = self.app.state.ledger
        self.texts: list[str] = []

    def __enter__(self) -> "Run":
        self._served = Served(self.app).start()
        self.client = httpx.Client(base_url=self._served.url, timeout=30, trust_env=False)
        return self

    def __exit__(self, *exc) -> None:
        self.client.close()
        self._served.stop()

    def perform(self, **body) -> httpx.Response:
        request = {"persona_id": "rashed", "source": {"kind": "sample"}, "duration_s": SECONDS, "allow_live": True, **body}
        response = self.client.post("/v1/performances", json=request)
        self.texts.append(response.text)
        return response

    def spent(self) -> int:
        return self.ledger.month_spent("elevenlabs")

    def nothing_secret_was_written(self) -> None:
        for text in self.texts:
            assert FAKE_KEY not in text and MARK not in text
        for path in self.settings.data_dir.rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                assert FAKE_KEY.encode() not in data, f"the key is in {path.name}"
                assert MARK.encode() not in data, f"text from the provider is in {path.name}"


def script(fake, scenario: Scenario) -> None:
    fake.post_response, fake.subscription_response = scenario.post, scenario.account
    for name, value in scenario.attrs:
        setattr(fake, name, value)


def refused_code(response: httpx.Response) -> tuple[str, str]:
    """The error of a refused request: said at once, or by the job that failed."""
    body = response.json()
    if response.status_code == 202:
        assert body["status"] == "failed" and body["performance"] is None, body
        return body["error"]["code"], body["error"]["message"]
    assert response.status_code >= 400 and set(body) == {"error"}
    return body["error"]["code"], body["error"]["message"]


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_a_failure_costs_a_warning_never_a_second_call(settings, fake, scenario):
    script(fake, scenario)
    start = fake.character_count
    with Run(settings, fake, scenario) as run:
        # 1. "auto": the performance is still made, with the local voice, and says why
        response = run.perform(seed=1)
        assert response.status_code == 202, response.text
        job = response.json()
        assert job["status"] == "done", job
        performance = job["performance"]
        assert (performance["origin"], performance["provider"]) == ("local", "local-dsp")
        warning = job["warnings"][0]
        assert warning.startswith(f"ElevenLabs was not used ({scenario.code}):") and "local-dsp" in warning, warning
        assert scenario.says.lower() in warning.lower(), warning
        assert fake.conversions == scenario.posts                             # 3. sent once at most, never repeated
        if scenario.ledger == "measured":
            assert run.spent() == fake.character_count - start                # 4. whatever was taken is in the ledger
        else:
            assert run.ledger.calls() == [] and fake.character_count == start

        # 2. naming ElevenLabs is strict: the same failure is the request's error
        fake.charge_on_failure = True                                         # this time the failed call is billed
        code, message = refused_code(run.perform(seed=2, provider="elevenlabs"))
        assert code == scenario.code and message
        assert fake.conversions == 2 * scenario.posts
        if scenario.ledger == "measured":
            assert run.spent() == fake.character_count - start
        else:
            assert run.ledger.calls() == [] and fake.character_count == start
        assert all(row["status"] == "failed" for row in run.ledger.calls())

        # 6. with the fault gone, the first request is converted: the failure was not cached
        if scenario.posts == 1:
            fake.post_response, fake.charge_on_failure = None, False
            healed = run.perform(seed=1).json()
            assert healed["performance"]["origin"] == "live" and "warnings" not in healed, healed
            assert fake.conversions == 3 and run.spent() == fake.character_count - start
        run.nothing_secret_was_written()                                      # 5.


# ---------------------------------------------------------------- the conversion worked, but the account read after it did not

def test_when_the_balance_cannot_be_read_afterwards_the_estimate_is_counted(settings, fake):
    fake.subscription_response, fake.subscription_when = cur(500, "internal_error"), "after_post"
    start = fake.character_count
    with Run(settings, fake) as run:
        job = run.perform().json()
        assert job["status"] == "done" and job["performance"]["origin"] == "live" and "warnings" not in job
        assert fake.conversions == 1 and fake.character_count - start == 23   # the fake's own rate
        row = run.ledger.calls()[0]
        assert (row["status"], row["credits_charged"], row["balance_after"]) == ("ok", None, None)      # unknown, and recorded as unknown
        assert run.spent() == ESTIMATE                                        # counted at the estimate until it is known
        again = run.perform().json()                                          # the result is cached all the same
        assert again["performance"]["origin"] == "cached" and fake.conversions == 1
        run.nothing_secret_was_written()


def test_a_balance_that_went_down_during_the_call_is_not_taken_for_a_refund(settings, fake):
    fake.subscription_response, fake.subscription_when = {"character_count": 0}, "after_post"       # the month rolled over
    with Run(settings, fake) as run:
        job = run.perform().json()
        assert job["performance"]["origin"] == "live"
        row = run.ledger.calls()[0]
        assert row["status"] == "ok" and row["credits_charged"] is None and run.spent() == ESTIMATE


def test_an_account_that_becomes_billable_during_a_call_is_not_used_again(settings, fake):
    fake.subscription_response, fake.subscription_when = {"tier": "creator"}, "after_post"
    with Run(settings, fake) as run:
        first = run.perform(seed=1).json()
        assert first["performance"]["origin"] == "live" and fake.conversions == 1
        fake.subscription_response, fake.tier = None, "creator"               # and it stays that way
        second = run.perform(seed=2).json()
        assert second["performance"]["origin"] == "local" and fake.conversions == 1     # no second conversion
        assert "provider_unavailable" in second["warnings"][0] and "tier" in second["warnings"][0]
        code, _ = refused_code(run.perform(seed=3, provider="elevenlabs"))
        assert code == "provider_unavailable" and fake.conversions == 1


def test_a_failure_while_live_is_off_is_impossible_because_nothing_is_sent(settings, fake):
    fake.post_response = cur(500, "internal_error")
    app = create_app(dataclasses.replace(live(settings, fake), live=False), provider_factory=as_real)
    with Served(app) as served, httpx.Client(base_url=served.url, timeout=30, trust_env=False) as client:
        body = {"persona_id": "rashed", "source": {"kind": "sample"}, "duration_s": SECONDS, "allow_live": True}
        job = client.post("/v1/performances", json=body).json()
        assert job["performance"]["origin"] == "local" and "live_disabled" in job["warnings"][0]
        assert fake.requests == []                                            # not even the balance was read


def test_the_scenarios_cover_every_documented_error_identifier():
    """The identifiers of ElevenLabs' error reference, as read on 20 December 2026."""
    documented = {
        "invalid_parameters", "invalid_voice_id", "unsupported_model", "invalid_audio", "invalid_audio_format", "invalid_output_format",
        "audio_too_long", "audio_too_short", "invalid_file_type", "request_too_large",                 # 400
        "invalid_api_key", "missing_api_key", "unauthorized",                                          # 401
        "insufficient_credits",                                                                        # 402
        "insufficient_permissions", "feature_not_available", "subscription_required", "voice_access_denied", "model_access_denied",
        "forbidden",                                                                                   # 403
        "voice_not_found", "model_not_found",                                                          # 404
        "conflict",                                                                                    # 409
        "rate_limit_exceeded", "concurrent_limit_exceeded", "system_busy",                             # 429
        "internal_error",                                                                              # 500
        "service_unavailable", "maintenance",                                                          # 503
        "quota_exceeded", "max_character_limit_exceeded", "too_many_concurrent_requests",              # the older format
    }
    scripted = set()
    for scenario in SCENARIOS:
        for answer in (scenario.post, scenario.account):
            if isinstance(answer, tuple) and isinstance(answer[1], dict) and isinstance(answer[1].get("detail"), dict):
                scripted.add(answer[1]["detail"].get("status"))
    assert documented <= scripted, sorted(documented - scripted)
