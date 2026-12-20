"""A fake ElevenLabs on localhost, for tests only. Nothing here talks to ElevenLabs.

Written from the documented shapes (public API reference and help pages read on 19 and 20
December 2026, and docs/PERSONA_ROADMAP.md section 3.1):

- ``GET /v1/user/subscription`` answers with the fields of the documented example response;
- ``POST /v1/voice-changer/{voice_id}`` takes multipart ``audio`` plus ``model_id``,
  ``voice_changer_mode``, ``seed`` ... and the query ``output_format``, and answers 200 with audio;
- an error is ``{"detail": {"type", "code", "message", "status", "request_id", "param"}}`` (the
  current format, in which ``status`` repeats ``code``) or the older ``{"detail": {"status",
  "message"}}``; ``error_body`` builds either;
- a 422 carries ``{"detail": [{"loc", "msg", "type"}]}``;
- copyrighted audio is answered with a 400 and the status ``copyrighted_material_detected`` (the
  Voice Changer capability page). The page does not show the body, so its shape here is an assumption;
- a successful answer carries the ``request-id`` and ``character-cost`` headers (API reference, introduction);
- ``POST /v1/text-to-voice/design`` takes ``voice_description``, ``text``, ``model_id`` ... and answers
  ``{"previews": [{"audio_base_64", "generated_voice_id", "media_type", "duration_secs", "language"}], "text"}``,
  charging the text's characters once for three previews; ``POST /v1/text-to-voice`` saves one
  preview as a voice (``voice_name``, ``voice_description``, ``generated_voice_id``) and answers
  ``{"voice_id", ...}``, taking a voice slot and no credits (API reference, Text to Voice).

A test can script any answer at all (``post_response``, ``subscription_response``), so the
Studio's handling does not depend on these shapes being right.

The fake keeps a balance and charges per second of audio at a rate that is deliberately **not** the
Studio's estimate, so a test can tell a measured charge from an estimated one.
"""
from __future__ import annotations

import asyncio
import base64
import io
import math
import time
from dataclasses import dataclass, field

import numpy as np
import soundfile as sf
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

FAKE_KEY = "fake-key-for-the-localhost-test-server"          # not a real key: it only opens this fake
KNOWN_VOICES = ("voice-rashed-test", "voice-nova-test")


@dataclass
class FakeAccount:
    api_key: str = FAKE_KEY
    tier: str = "free"
    status: str = "free"
    character_count: int = 1200
    character_limit: int = 10000
    next_reset_unix: int = field(default_factory=lambda: int(time.time()) + 20 * 86400)
    max_credit_limit_extension: object = 0
    has_open_invoices: bool = False
    credits_per_second: float = 23.0          # the Studio estimates 20 per second (1,200 a minute)
    charge_on_failure: bool = False
    fail: str | None = None                   # copyright | quota | busy | server | plan | garbage | hang | validation
    hang_s: float = 1.5
    fail_subscription_after: int | None = None   # after this many reads, the subscription endpoint answers 500
    # Scripted answers. A response is (status, body): a dict or list is sent as JSON, bytes as audio/mpeg,
    # a string as text/html. "hang" answers after hang_s; "truncated" cuts the connection mid-body;
    # ("redirect", url) answers 302.
    post_response: object = None              # the voice changer answers with this instead of converting
    subscription_response: object = None      # (status, body) | "hang" | {field: value} overriding the normal answer
    subscription_when: str = "always"         # "always" | "after_post" (only the first read after each conversion)
    post_pending: bool = False
    requests: list = field(default_factory=list)
    subscription_reads: int = 0
    conversions: int = 0
    voice_slots_used: int = 0
    voice_limit: int = 3
    design_response: object = None            # a scripted answer for the voice-design call
    designs: int = 0
    saved_voices: list = field(default_factory=list)
    seen_keys: list = field(default_factory=list)   # every xi-api-key the fake was sent (the redaction tests look for leaks elsewhere)

    def reset(self) -> None:
        fresh = FakeAccount()
        self.__dict__.update(fresh.__dict__)

    def subscription_json(self) -> dict:
        return {
            "tier": self.tier, "character_count": self.character_count, "character_limit": self.character_limit,
            "max_character_limit_extension": None, "max_credit_limit_extension": self.max_credit_limit_extension,
            "can_extend_character_limit": False, "allowed_to_extend_character_limit": False,
            "voice_slots_used": self.voice_slots_used, "professional_voice_slots_used": 0, "professional_voice_slots_used_in_workspace": 0,
            "voice_limit": self.voice_limit, "voice_add_edit_counter": 2, "professional_voice_limit": 0, "can_extend_voice_limit": False,
            "can_use_instant_voice_cloning": False, "can_use_professional_voice_cloning": False,
            "current_overage": {"amount": "0", "currency": "usd"}, "status": self.status, "open_invoices": [],
            "has_open_invoices": self.has_open_invoices, "next_character_count_reset_unix": self.next_reset_unix,
            "currency": None, "billing_period": None, "character_refresh_period": "monthly_period", "next_invoice": None,
        }


def error_body(code: str, message: str = "The request failed.", *, fmt: str = "current", type_: str = "invalid_request") -> dict:
    """An ElevenLabs error body in the current or the older documented format."""
    if fmt == "legacy":
        return {"detail": {"status": code, "message": message}}
    return {"detail": {"type": type_, "code": code, "message": message, "status": code, "request_id": "req_fake_0001", "param": None}}


def _detail(status_code: int, status: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": {"status": status, "message": message}})


class _Truncated(Response):
    """Promises 4096 bytes, sends a few, and lets the server drop the connection."""

    async def __call__(self, scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"audio/mpeg"), (b"content-length", b"4096")]})
        await send({"type": "http.response.body", "body": b"ID3", "more_body": False})


async def _scripted(account, script):
    """The response for a scripted answer."""
    if script == "hang":
        await asyncio.sleep(account.hang_s)
        return _detail(504, "timeout", "too late")
    if script == "truncated":
        return _Truncated()
    kind, body = script
    if kind == "redirect":
        return Response(status_code=302, headers={"location": str(body)})
    if isinstance(body, (dict, list)):
        return JSONResponse(status_code=kind, content=body)
    if isinstance(body, bytes):
        return Response(status_code=kind, content=body, media_type="audio/mpeg")
    return Response(status_code=kind, content=str(body), media_type="text/html")


def build_fake(account: FakeAccount) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def authorised(request: Request) -> bool:
        account.seen_keys.append(request.headers.get("xi-api-key"))
        return request.headers.get("xi-api-key") == account.api_key

    def receipt(cost: int) -> dict:
        return {"request-id": f"req_fake_{len(account.requests):04d}", "character-cost": str(cost)}

    @app.post("/v1/text-to-voice/design")
    async def design(request: Request):
        body = await request.json()
        account.requests.append(("POST", "/v1/text-to-voice/design", dict(request.query_params), body))
        account.designs += 1
        if not authorised(request):
            return _detail(401, "invalid_api_key", "Invalid API key")
        if account.design_response is not None:
            return await _scripted(account, account.design_response)
        text = body.get("text") or ""
        if not isinstance(body.get("voice_description"), str) or not 100 <= len(text) <= 1000:
            return JSONResponse(status_code=422, content={"detail": [{"loc": ["body", "text"], "msg": "100 to 1000 characters", "type": "value_error"}]})
        cost = len(text)
        account.character_count += cost
        tone = io.BytesIO()
        sf.write(tone, (0.2 * np.sin(np.arange(4410) * 2 * np.pi * 220 / 44100)).astype(np.float32), 44100, format="MP3",
                 subtype="MPEG_LAYER_III")
        previews = [{"audio_base_64": base64.b64encode(tone.getvalue()).decode("ascii"), "generated_voice_id": f"gen-{account.designs}-{n}",
                     "media_type": "audio/mpeg", "duration_secs": 0.1, "language": "ar"} for n in range(1, 4)]
        return JSONResponse(content={"previews": previews, "text": text}, headers=receipt(cost))

    @app.post("/v1/text-to-voice")
    async def save_voice(request: Request):
        body = await request.json()
        account.requests.append(("POST", "/v1/text-to-voice", dict(request.query_params), body))
        if not authorised(request):
            return _detail(401, "invalid_api_key", "Invalid API key")
        if account.voice_slots_used >= account.voice_limit:
            return _detail(400, "voice_limit_reached", "You have reached your maximum amount of custom voices")
        if not all(isinstance(body.get(k), str) and body.get(k) for k in ("voice_name", "voice_description", "generated_voice_id")):
            return JSONResponse(status_code=422, content={"detail": [{"loc": ["body"], "msg": "Field required", "type": "missing"}]})
        account.voice_slots_used += 1
        voice_id = f"voice-designed-{len(account.saved_voices) + 1}"
        account.saved_voices.append((voice_id, body))
        return {"voice_id": voice_id, "name": body["voice_name"], "category": "generated"}

    @app.get("/v1/user/subscription")
    async def subscription(request: Request):
        account.requests.append(("GET", "/v1/user/subscription"))
        account.subscription_reads += 1
        if not authorised(request):
            return _detail(401, "invalid_api_key", "Invalid API key")
        if account.fail_subscription_after is not None and account.subscription_reads > account.fail_subscription_after:
            return _detail(500, "internal_server_error", "Something went wrong")
        script = account.subscription_response
        if script is not None and (account.subscription_when == "always" or account.post_pending):
            account.post_pending = False
            if isinstance(script, dict):
                return {**account.subscription_json(), **script}
            return await _scripted(account, script)
        account.post_pending = False
        return account.subscription_json()

    @app.post("/v1/voice-changer/{voice_id}")
    async def voice_changer(voice_id: str, request: Request):
        form = await request.form()
        upload = form.get("audio")
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
        account.requests.append(("POST", f"/v1/voice-changer/{voice_id}", dict(request.query_params), fields,
                                 getattr(upload, "filename", None)))
        account.conversions += 1
        account.post_pending = True
        if not authorised(request):
            return _detail(401, "invalid_api_key", "Invalid API key")
        if upload is None or isinstance(upload, str):
            return JSONResponse(status_code=422, content={"detail": [{"loc": ["body", "audio"], "msg": "Field required", "type": "missing"}]})
        if account.fail == "validation" or "model_id" not in fields:
            return JSONResponse(status_code=422, content={"detail": [{"loc": ["body", "model_id"], "msg": "Field required", "type": "missing"}]})
        if voice_id not in KNOWN_VOICES and voice_id not in {v for v, _ in account.saved_voices}:
            return _detail(404, "voice_not_found", "A voice with that id does not exist")
        samples, rate = sf.read(io.BytesIO(await upload.read()), dtype="float32", always_2d=True)
        mono = samples.mean(axis=1)
        seconds = len(mono) / rate
        charge = int(math.ceil(seconds * account.credits_per_second))

        if account.post_response is not None:                    # a scripted answer
            script = account.post_response
            status = script[0] if isinstance(script, tuple) else 200
            if status == 200 or account.charge_on_failure:       # a 200, a hang and a cut connection are charged
                account.character_count += charge
            return await _scripted(account, script)
        failures = {
            "copyright": (400, "copyrighted_material_detected", "The uploaded audio matches copyrighted material"),
            "quota": (401, "quota_exceeded", "This request exceeds your quota"),
            "busy": (429, "system_busy", "The system is busy"),
            "server": (500, "internal_server_error", "Something went wrong"),
            "plan": (402, "paid_plan_required", "This feature needs a paid plan"),
        }
        if account.fail in failures:
            if account.charge_on_failure:
                account.character_count += charge
            code, status, message = failures[account.fail]
            return _detail(code, status, message)
        account.character_count += charge
        if account.fail == "hang":
            await asyncio.sleep(account.hang_s)                  # the charge above has already happened
        if account.fail == "garbage":
            return Response(content=b"this is not audio", media_type="audio/mpeg")
        if account.fail == "late":                               # a codec delay of 40 ms, to test the re-alignment
            mono = np.concatenate([np.zeros(int(0.040 * rate), dtype=np.float32), mono])
        out = io.BytesIO()
        sf.write(out, np.clip(0.9 * mono, -1, 1), rate, format="MP3", subtype="MPEG_LAYER_III")
        return Response(content=out.getvalue(), media_type="audio/mpeg", headers=receipt(charge))

    return app
