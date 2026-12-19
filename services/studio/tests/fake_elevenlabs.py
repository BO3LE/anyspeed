"""A fake ElevenLabs on localhost, for tests only. Nothing here talks to ElevenLabs.

Written from the documented shapes (API reference pages read on 19 December 2026, and
docs/PERSONA_ROADMAP.md section 3.1):

- ``GET /v1/user/subscription`` answers with the fields of the documented example response;
- ``POST /v1/voice-changer/{voice_id}`` takes multipart ``audio`` plus ``model_id``,
  ``voice_changer_mode``, ``seed`` ... and the query ``output_format``, and answers 200 with audio;
- a 422 carries ``{"detail": [{"loc", "msg", "type"}]}``;
- a copyright match is a 400 with the status ``copyrighted_material_detected``.

Not documented on a page that could be read, and therefore an assumption: that other errors look
like ``{"detail": {"status": "...", "message": "..."}}``. The Studio's client does not rely on it.

The fake keeps a balance and charges per second of audio at a rate that is deliberately **not** the
Studio's estimate, so a test can tell a measured charge from an estimated one.
"""
from __future__ import annotations

import asyncio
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
    requests: list = field(default_factory=list)
    subscription_reads: int = 0
    conversions: int = 0

    def reset(self) -> None:
        fresh = FakeAccount()
        self.__dict__.update(fresh.__dict__)

    def subscription_json(self) -> dict:
        return {
            "tier": self.tier, "character_count": self.character_count, "character_limit": self.character_limit,
            "max_character_limit_extension": None, "max_credit_limit_extension": self.max_credit_limit_extension,
            "can_extend_character_limit": False, "allowed_to_extend_character_limit": False,
            "voice_slots_used": 2, "professional_voice_slots_used": 0, "professional_voice_slots_used_in_workspace": 0,
            "voice_limit": 3, "voice_add_edit_counter": 2, "professional_voice_limit": 0, "can_extend_voice_limit": False,
            "can_use_instant_voice_cloning": False, "can_use_professional_voice_cloning": False,
            "current_overage": {"amount": "0", "currency": "usd"}, "status": self.status, "open_invoices": [],
            "has_open_invoices": self.has_open_invoices, "next_character_count_reset_unix": self.next_reset_unix,
            "currency": None, "billing_period": None, "character_refresh_period": "monthly_period", "next_invoice": None,
        }


def _detail(status_code: int, status: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": {"status": status, "message": message}})


def build_fake(account: FakeAccount) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def authorised(request: Request) -> bool:
        return request.headers.get("xi-api-key") == account.api_key

    @app.get("/v1/user/subscription")
    async def subscription(request: Request):
        account.requests.append(("GET", "/v1/user/subscription"))
        account.subscription_reads += 1
        if not authorised(request):
            return _detail(401, "invalid_api_key", "Invalid API key")
        if account.fail_subscription_after is not None and account.subscription_reads > account.fail_subscription_after:
            return _detail(500, "internal_server_error", "Something went wrong")
        return account.subscription_json()

    @app.post("/v1/voice-changer/{voice_id}")
    async def voice_changer(voice_id: str, request: Request):
        form = await request.form()
        upload = form.get("audio")
        fields = {k: v for k, v in form.items() if isinstance(v, str)}
        account.requests.append(("POST", f"/v1/voice-changer/{voice_id}", dict(request.query_params), fields,
                                 getattr(upload, "filename", None)))
        account.conversions += 1
        if not authorised(request):
            return _detail(401, "invalid_api_key", "Invalid API key")
        if upload is None or isinstance(upload, str):
            return JSONResponse(status_code=422, content={"detail": [{"loc": ["body", "audio"], "msg": "Field required", "type": "missing"}]})
        if account.fail == "validation" or "model_id" not in fields:
            return JSONResponse(status_code=422, content={"detail": [{"loc": ["body", "model_id"], "msg": "Field required", "type": "missing"}]})
        if voice_id not in KNOWN_VOICES:
            return _detail(404, "voice_not_found", "A voice with that id does not exist")
        samples, rate = sf.read(io.BytesIO(await upload.read()), dtype="float32", always_2d=True)
        mono = samples.mean(axis=1)
        seconds = len(mono) / rate
        charge = int(math.ceil(seconds * account.credits_per_second))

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
        return Response(content=out.getvalue(), media_type="audio/mpeg")

    return app
