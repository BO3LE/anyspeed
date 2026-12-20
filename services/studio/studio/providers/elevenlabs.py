"""The ElevenLabs provider: singing voice conversion with Voice Changer v2. It ships switched off.

Written from the public API reference and docs/PERSONA_ROADMAP.md section 3.1; it has never been
run against ElevenLabs. It is tested only against a fake server on localhost. Re-checked against
the current reference on 20 December 2026 (docs/ELEVENLABS_RUNBOOK.md, "Sources"):
``eleven_voice_changer_v2`` is the current Voice Changer model and ``voice_changer_mode=singing``
"keeps the sung key and uses the singing model"; a request without ``model_id`` falls back to the
deprecated English model, which is why the model is always sent.

    POST {base}/v1/voice-changer/{voice_id}?output_format=mp3_44100_128
        header  xi-api-key
        form    audio (file), model_id, voice_changer_mode, seed, [pitch_shift_semitones], [remove_background_noise]
        200     the converted audio; headers ``request-id`` and ``character-cost`` (documented in the
                API introduction) are kept as provenance
    GET  {base}/v1/user/subscription
        200     tier, character_count, character_limit, next_character_count_reset_unix,
                max_credit_limit_extension, ...

Nothing here can spend a credit unless all of these hold at once:

1. ``STUDIO_ELEVENLABS_LIVE=1`` for this run;
2. the caller holds a permit, which the Studio hands out only for a request with ``allow_live``;
3. a base URL and a key are configured, and a voice id exists for the persona;
4. the account, read just before the call, is on the free tier with no credit-limit extension;
5. the ledger allows the estimated cost (monthly cap, live reserve, credits left).

The key is only ever sent to a server on this machine or, in live mode, to an https host under
elevenlabs.io. A POST is never retried: a retry could be charged twice.
"""
from __future__ import annotations

import io
import json
import logging
import math
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import httpx
import soundfile as sf

from anyspeed_contracts import Conversion, Persona

from .. import audio
from ..config import Secret, is_elevenlabs_url, is_loopback_url
from ..ledger import BudgetExceeded, Ledger
from ..personas import PersonaStore
from .base import COPYRIGHT, NETWORK, QUOTA, REJECTED, UNAVAILABLE, LiveDisabled, ProviderError, VoiceSignature

log = logging.getLogger("studio.elevenlabs")

DEFAULT_MODEL = "eleven_voice_changer_v2"
FREE_OUTPUT_FORMAT = "mp3_44100_128"          # the only output format documented for the Free plan
MAX_SEED = 4294967295
REAL_ACCOUNT = "elevenlabs"
SIMULATED_ACCOUNT = "simulated"

# Identifiers ElevenLabs puts in an error body, by what they mean for the Studio. The names come from
# its public error reference (read on 20 December 2026): the current body is
# {"detail": {"type", "code", "message", "status", "request_id", "param"}}, the older one
# {"detail": {"status", "message"}}, and a 422 carries a list of {"loc", "msg", "type"}.
# Names marked "not documented" were not on a page that could be read; they are matched in case they exist.
_COPYRIGHT_IDS = ("copyrighted_material_detected",)                     # the Voice Changer capability page: a 400 with this status
_QUOTA_IDS = ("quota_exceeded", "insufficient_credits", "credit_limit")
_PERMISSION_IDS = ("insufficient_permissions", "missing_permissions")   # the second is not documented
_KEY_IDS = ("invalid_api_key", "missing_api_key", "unauthorized")
_PLAN_IDS = ("feature_not_available", "subscription_required", "voice_access_denied", "model_access_denied",
             "paid_plan_required", "payment_required", "free_users_not_allowed")       # the last three are not documented
_ABUSE_IDS = ("detected_unusual_activity",)                             # not documented; the message is
_BUSY_IDS = ("rate_limit_exceeded", "concurrent_limit_exceeded", "system_busy", "too_many_concurrent_requests")
_MISSING_IDS = ("voice_not_found", "model_not_found")
_SLUG = re.compile(r"^[a-z][a-z0-9_]{2,59}$")


@dataclass(frozen=True)
class Subscription:
    """The fields of ``GET /v1/user/subscription`` the Studio uses."""

    tier: str
    character_count: int                       # credits used in this billing period
    character_limit: int                       # credits the period allows
    next_reset_unix: int | None
    max_credit_limit_extension: Any            # 0 means usage-based billing is disabled; a number or "unlimited" means it is not
    max_character_limit_extension: Any         # the deprecated name of the same thing
    status: str | None
    has_open_invoices: bool
    overage_amount: str | None
    read_at: float
    voice_slots_used: int | None = None        # custom voices saved in the account
    voice_limit: int | None = None             # custom voice slots the plan allows (3 on Free)

    @classmethod
    def from_json(cls, data: Any) -> "Subscription":
        if not isinstance(data, dict):
            raise ProviderError(REJECTED, "the subscription response was not an object")
        try:
            tier = str(data["tier"])
            used = int(data["character_count"])
            limit = int(data["character_limit"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError(REJECTED, "the subscription response lacks tier, character_count or character_limit") from exc
        reset = data.get("next_character_count_reset_unix")
        overage = data.get("current_overage")
        return cls(tier=tier, character_count=used, character_limit=limit,
                   next_reset_unix=int(reset) if isinstance(reset, (int, float)) and not isinstance(reset, bool) else None,
                   max_credit_limit_extension=data.get("max_credit_limit_extension"),
                   max_character_limit_extension=data.get("max_character_limit_extension"),
                   status=data.get("status") if isinstance(data.get("status"), str) else None,
                   has_open_invoices=bool(data.get("has_open_invoices", False)),
                   overage_amount=str(overage.get("amount")) if isinstance(overage, dict) and overage.get("amount") is not None else None,
                   read_at=time.time(), voice_slots_used=_whole(data.get("voice_slots_used")), voice_limit=_whole(data.get("voice_limit")))

    @property
    def remaining(self) -> int:
        return self.character_limit - self.character_count

    def billing_refusal(self) -> str | None:
        """Why this account may not be used for live conversion, or None when it is a plain free account.

        The contract's rule is: not the free tier, or a credit-limit extension is set. Open invoices,
        an overage and a disabled account are refused as well, because each means the same thing:
        money is or could be involved.
        """
        if self.tier.strip().lower() != "free":
            return f"the account's tier is {self.tier!r}, not 'free'"
        for name, value in (("max_credit_limit_extension", self.max_credit_limit_extension),
                            ("max_character_limit_extension", self.max_character_limit_extension)):
            if value is None or value == 0 or value is False:
                continue
            return f"the account has a credit-limit extension ({name} = {value!r}); usage-based billing must be off"
        if self.has_open_invoices:
            return "the account has open invoices"
        if self.overage_amount is not None:
            try:
                if float(self.overage_amount) != 0.0:
                    return "the account shows an overage"
            except ValueError:
                return "the account shows an overage that could not be read"
        if self.status == "free_disabled":
            return "the account is disabled (status free_disabled)"
        return None


def _whole(value: Any) -> int | None:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def receipt_of(response: httpx.Response) -> dict:
    """What ElevenLabs says about one call in its response headers: ``request-id`` and ``character-cost``
    (API reference, introduction). Absent headers are None. Nothing secret is in either."""
    cost = response.headers.get("character-cost")
    try:
        cost_value: int | None = int(float(cost)) if cost is not None and cost.strip() else None
    except ValueError:
        cost_value = None
    request_id = response.headers.get("request-id")
    return {"request_id": request_id.strip()[:128] if request_id else None, "character_cost": cost_value}


def _error_ids(body: Any) -> list[str]:
    """Every short identifier-like string in an error body, wherever it sits: the specific ones
    (``code``, ``status``, ``error``) first, the general ``type`` after them."""
    specific: list[str] = []
    general: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                if key in ("status", "code", "error") and isinstance(inner, str):
                    specific.append(inner.strip().lower())
                elif key == "type" and isinstance(inner, str):
                    general.append(inner.strip().lower())
                walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    walk(body)
    return list(dict.fromkeys(specific + general))


def classify_error(status_code: int, text: str) -> ProviderError:
    """Turn an error response into one of the Studio's failure kinds.

    The body is searched rather than trusted to have one shape: ElevenLabs documents two error
    formats, gives the copyright refusal's status and identifier but not its body, and a gateway in
    front of it may answer with something else entirely. The message names the HTTP status and, when the body carries one,
    its identifier; it never repeats free text from the body.
    """
    try:
        body = json.loads(text) if text else None
    except ValueError:
        body = None
    ids = _error_ids(body)
    lowered = (text or "").lower()

    def has(names: tuple[str, ...]) -> bool:
        return any(n in ids for n in names) or any(n in lowered for n in names)

    named = next((i for i in ids if _SLUG.match(i) and i not in ("error", "missing", "value_error")), None)
    what = f"HTTP {status_code}, {named}" if named else f"HTTP {status_code}"

    if has(_COPYRIGHT_IDS) or (status_code == 400 and "copyright" in lowered):
        return ProviderError(COPYRIGHT, f"ElevenLabs refused the audio as copyrighted material ({what})")
    if has(_ABUSE_IDS) or "unusual activity" in lowered:
        return ProviderError(UNAVAILABLE, f"ElevenLabs has disabled free-tier use for this account or network: unusual activity ({what})")
    if has(_QUOTA_IDS):
        return ProviderError(QUOTA, f"ElevenLabs refused the call: the account's credits are used up ({what})")
    if has(_PERMISSION_IDS):
        return ProviderError(UNAVAILABLE, f"the API key lacks a permission this call needs ({what}); see ELEVENLABS_SETUP.md")
    if status_code == 429 or has(_BUSY_IDS):
        return ProviderError(UNAVAILABLE, f"ElevenLabs is busy or limiting requests ({what}); the call was not repeated")
    if status_code == 402 or has(_PLAN_IDS):
        return ProviderError(UNAVAILABLE, f"ElevenLabs refused the call: it is not available to this account or plan ({what})")
    if status_code == 401 or has(_KEY_IDS):
        return ProviderError(UNAVAILABLE, f"ElevenLabs did not accept the API key ({what})")
    if status_code == 403:
        return ProviderError(UNAVAILABLE, f"ElevenLabs refused the call for this key or account ({what})")
    if status_code == 404 or has(_MISSING_IDS):
        return ProviderError(UNAVAILABLE, f"ElevenLabs does not know this voice, model or endpoint ({what})")
    if status_code >= 500:
        return ProviderError(NETWORK, f"ElevenLabs had a server error ({what})")
    if 300 <= status_code < 400:
        return ProviderError(REJECTED, f"ElevenLabs answered with a redirect, which is not followed ({what})")
    return ProviderError(REJECTED, f"ElevenLabs rejected the request ({what})")


class ElevenLabsClient:
    """The two HTTP calls. It refuses to talk to anything but localhost unless live mode is on."""

    def __init__(self, base_url: str, api_key: Secret, *, live: bool, timeout_s: float = 120.0):
        self.base_url = (base_url or "").rstrip("/")
        self._key = api_key
        self._live = bool(live)
        self._timeout = timeout_s
        self.last_receipt: dict | None = None     # the headers of the last voice-changer answer (provenance)

    @property
    def is_loopback(self) -> bool:
        return bool(self.base_url) and is_loopback_url(self.base_url)

    def target_problem(self) -> str | None:
        """Why no request may be sent to the configured base URL, or None."""
        if not self.base_url:
            return "no base URL is configured (STUDIO_ELEVENLABS_BASE_URL)"
        if is_loopback_url(self.base_url):
            return None
        if not self._live:
            return "the base URL is not a local test server and live mode is off"
        if not is_elevenlabs_url(self.base_url):
            return "the base URL is neither a local test server nor an https host under elevenlabs.io"
        return None

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """One request to the configured server, under the same target and key rules as every other call.
        Used by the account and voice-design scripts. Never retried."""
        return self._send(method, path, **kwargs)

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        problem = self.target_problem()
        if problem is not None:
            raise LiveDisabled(problem)
        if not self._key:
            raise ProviderError(UNAVAILABLE, "no API key in services/studio/.env")
        try:
            # trust_env=False: no proxy or certificate settings picked up from the environment
            with httpx.Client(timeout=self._timeout, trust_env=False, follow_redirects=False) as http:
                return http.request(method, self.base_url + path, headers={"xi-api-key": self._key.reveal()}, **kwargs)
        except httpx.TimeoutException as exc:
            raise ProviderError(NETWORK, "the call to ElevenLabs timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(NETWORK, f"ElevenLabs could not be reached ({type(exc).__name__})") from exc

    def subscription(self) -> Subscription:
        """Read the account's tier and balance. Costs no credits."""
        response = self._send("GET", "/v1/user/subscription")
        if response.status_code != 200:
            raise classify_error(response.status_code, response.text)
        try:
            return Subscription.from_json(response.json())
        except ValueError as exc:
            raise ProviderError(REJECTED, "the subscription response was not JSON") from exc

    def voice_changer(self, voice_id: str, vocal_path: str, *, model_id: str, mode: str, seed: int,
                      pitch_shift_semitones: float = 0.0, remove_background_noise: bool = False,
                      output_format: str = FREE_OUTPUT_FORMAT) -> bytes:
        """Convert one vocal. This is the only call that costs credits."""
        form: dict[str, str] = {"model_id": model_id, "voice_changer_mode": mode, "seed": str(int(seed))}
        if pitch_shift_semitones:
            form["pitch_shift_semitones"] = repr(float(pitch_shift_semitones))
        if remove_background_noise:
            form["remove_background_noise"] = "true"
        with open(vocal_path, "rb") as handle:
            response = self._send("POST", f"/v1/voice-changer/{voice_id}", params={"output_format": output_format},
                                  data=form, files={"audio": ("vocal.wav", handle, "audio/wav")})
        self.last_receipt = receipt_of(response)
        if response.status_code != 200:
            raise classify_error(response.status_code, response.text)
        if not response.content:
            raise ProviderError(REJECTED, "ElevenLabs answered 200 with no audio")
        kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind in ("application/json", "text/html", "text/plain"):
            raise ProviderError(REJECTED, f"ElevenLabs answered 200 with {kind} instead of audio")
        return response.content


class ElevenLabsProvider:
    name = "elevenlabs"

    def __init__(self, *, client: ElevenLabsClient, personas: PersonaStore, ledger: Ledger, work_dir: Path, live: bool,
                 credits_per_minute: int, has_key: bool, simulated: bool | None = None):
        self._client = client
        self._personas = personas
        self._ledger = ledger
        self._work_dir = Path(work_dir)
        self._live = bool(live)
        self._credits_per_minute = int(credits_per_minute)
        self._has_key = bool(has_key)
        # A base URL on this machine is a test server, not ElevenLabs: its results are development
        # data and are labelled `mock`. Tests that exercise the live labels pass simulated=False.
        self.simulated = client.is_loopback if simulated is None else bool(simulated)
        self._permit = threading.local()
        self._call_lock = threading.Lock()
        self._billing_refusal: str | None = None
        self._last_subscription: Subscription | None = None
        self._receipts: dict[str, dict] = {}

    # ------------------------------------------------------------------ state

    @property
    def live(self) -> bool:
        return self._live

    @property
    def account(self) -> str:
        """The ledger keeps a test server's pretend spending apart from the real account's."""
        return SIMULATED_ACCOUNT if self.simulated else REAL_ACCOUNT

    def unavailable_reason(self) -> str | None:
        if not self._live:
            return "live conversion is off (STUDIO_ELEVENLABS_LIVE is not 1)"
        problem = self._client.target_problem()
        if problem is not None:
            return problem
        if not self._has_key:
            return "no API key in services/studio/.env"
        if self._billing_refusal is not None:
            return self._billing_refusal
        return None

    def available(self) -> bool:
        return self.unavailable_reason() is None

    def can_read_account(self) -> bool:
        """True when the zero-credit balance read may be made: live mode on, a permitted target, a key."""
        return self._live and self._client.target_problem() is None and self._has_key

    def estimate_credits(self, seconds: float) -> int:
        """A planning figure: the documented per-minute rate, rounded up. The ledger records the true cost."""
        return int(math.ceil(max(0.0, float(seconds)) * self._credits_per_minute / 60.0))

    def _entry(self, persona: Persona) -> dict | None:
        entry = self._personas.voice_entry(persona.id, "elevenlabs")
        return dict(entry) if entry is not None else None

    def readiness(self, persona: Persona) -> tuple[bool, str | None]:
        entry = self._entry(persona)
        if entry is None:
            return False, f"personas/{persona.id}/voice.json has no usable elevenlabs entry"
        if not entry.get("voice_id"):
            return False, "no ElevenLabs voice has been designed for this persona yet (voice_id is null)"
        reason = self.unavailable_reason()
        return (reason is None), reason

    def signature(self, persona: Persona) -> VoiceSignature | None:
        """None until the persona has a voice id: without one nothing can have been converted."""
        entry = self._entry(persona)
        if entry is None or not entry.get("voice_id"):
            return None
        parameters = {
            "endpoint": self.account,
            "output_format": FREE_OUTPUT_FORMAT,
            "pitch_shift_semitones": float(entry.get("pitch_shift_semitones", 0.0)),
            "remove_background_noise": bool(entry.get("remove_background_noise", False)),
        }
        return VoiceSignature("elevenlabs", str(entry.get("model_id") or DEFAULT_MODEL), str(entry["voice_id"]),
                              str(entry.get("voice_changer_mode") or "singing"), parameters)

    def receipt(self, cache_key: str) -> dict | None:
        """The provenance of the conversion stored under ``cache_key`` by this process (taken once)."""
        return self._receipts.pop(cache_key, None)

    @contextmanager
    def permit(self) -> Iterator[None]:
        """Allow this thread to make a paid call until the block ends. Given only for ``allow_live`` requests."""
        self._permit.active = True
        try:
            yield
        finally:
            self._permit.active = False

    # ------------------------------------------------------------------ account

    def subscription(self, *, max_age_s: float = 0.0) -> Subscription:
        """Read the account (no credits). Refused while live mode is off."""
        if not self._live:
            raise LiveDisabled("live conversion is off")
        last = self._last_subscription
        if last is not None and max_age_s > 0 and time.time() - last.read_at <= max_age_s:
            return last
        subscription = self._client.subscription()
        self._last_subscription = subscription
        self._billing_refusal = subscription.billing_refusal()
        return subscription

    def budget_refusal(self, estimate: int, subscription: Subscription) -> str | None:
        return self._ledger.refusal(self.account, estimate, used=subscription.character_count, limit=subscription.character_limit)

    # ------------------------------------------------------------------ conversion

    def convert(self, vocal_path: str, persona: Persona, *, seed: int) -> Conversion:
        if not self._live:
            raise LiveDisabled("live conversion is off (STUDIO_ELEVENLABS_LIVE is not 1)")
        if not getattr(self._permit, "active", False):
            raise LiveDisabled("the request did not allow a live conversion (allow_live)")
        problem = self._client.target_problem()
        if problem is not None:
            raise LiveDisabled(problem)
        if not self._has_key:
            raise ProviderError(UNAVAILABLE, "no API key in services/studio/.env")
        signature = self.signature(persona)
        if signature is None:
            raise ProviderError(UNAVAILABLE, f"no ElevenLabs voice has been designed for {persona.name} yet")
        if not 0 <= int(seed) <= MAX_SEED:
            raise ProviderError(REJECTED, f"seed must be 0..{MAX_SEED}")
        seconds = audio.duration_of(vocal_path)
        estimate = self.estimate_credits(seconds)
        key = signature.key(vocal_path, seed)

        with self._call_lock:                                  # one paid call at a time
            before = self.subscription()                       # a failure here means nothing was sent
            refusal = before.billing_refusal()
            if refusal is not None:
                raise ProviderError(UNAVAILABLE, f"live conversion refused: {refusal}")
            call_id = self._ledger.reserve(self.account, estimate=estimate, used=before.character_count,
                                           limit=before.character_limit, cache_key=key, persona_id=persona.id,
                                           seconds=seconds, period_end_unix=before.next_reset_unix)   # may raise BudgetExceeded
            failure: ProviderError | None = None
            payload = b""
            out_seconds = seconds
            after: Subscription | None = None
            try:
                try:
                    self._client.last_receipt = None
                    payload = self._client.voice_changer(
                        signature.voice_id or "", vocal_path, model_id=signature.model or DEFAULT_MODEL, mode=signature.mode or "singing",
                        seed=int(seed), pitch_shift_semitones=signature.parameters["pitch_shift_semitones"],
                        remove_background_noise=signature.parameters["remove_background_noise"])
                    info = sf.info(io.BytesIO(payload))
                    if info.frames <= 0:
                        raise ProviderError(REJECTED, "ElevenLabs returned audio with no samples")
                    out_seconds = info.frames / float(info.samplerate)
                except ProviderError as exc:
                    failure = exc
                except LiveDisabled as exc:
                    failure = ProviderError(UNAVAILABLE, str(exc))
                except Exception as exc:                       # noqa: BLE001 - e.g. the bytes are not audio
                    failure = ProviderError(REJECTED, f"the response could not be read as audio ({type(exc).__name__})")
                # Read the balance again whatever happened: a failed call may still have been charged.
                try:
                    after = self._client.subscription()
                    self._last_subscription = after
                    self._billing_refusal = after.billing_refusal()   # a tier that changed during the call stops the next one
                except (ProviderError, LiveDisabled):
                    after = None
            finally:
                charged: int | None = None
                if after is not None and after.character_count >= before.character_count:
                    charged = after.character_count - before.character_count
                self._ledger.close_call(call_id, status="ok" if failure is None and payload else "failed", credits_charged=charged,
                                        balance_after=after.character_count if after is not None else None,
                                        error=failure.message if failure is not None else None)
            if failure is not None:
                raise failure

        self._work_dir.mkdir(parents=True, exist_ok=True)
        path = self._work_dir / f"elevenlabs-{uuid.uuid4().hex}.mp3"
        path.write_bytes(payload)
        receipt = dict(self._client.last_receipt or {"request_id": None, "character_cost": None})
        receipt.update({"mode": signature.mode, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        self._receipts[key] = receipt
        log.info("conversion done: persona=%s seconds=%.2f estimated=%d charged=%s request=%s", persona.id, out_seconds, estimate,
                 charged, receipt.get("request_id"))
        return Conversion(audio_path=str(path), provider="elevenlabs", origin="live", seconds=out_seconds, cache_key=key,
                          credits_estimated=estimate, credits_charged=charged, model=signature.model, voice_id=signature.voice_id,
                          seed=int(seed))


__all__ = ["ElevenLabsClient", "ElevenLabsProvider", "Subscription", "classify_error", "receipt_of", "BudgetExceeded",
           "DEFAULT_MODEL", "FREE_OUTPUT_FORMAT", "REAL_ACCOUNT", "SIMULATED_ACCOUNT"]
