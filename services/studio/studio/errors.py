"""Error codes of the Studio's HTTP API (docs/STUDIO_CONTRACT.md, section 5)."""
from __future__ import annotations

from anyspeed_contracts import STUDIO_ERROR_CODES

# code -> HTTP status, for every code in the contract's STUDIO_ERROR_CODES.
HTTP_STATUS = {
    "bad_request": 400,
    "not_found": 404,
    "unknown_persona": 404,
    "unknown_maqam": 404,
    "too_long": 400,
    "license_forbids_changes": 403,
    "live_disabled": 403,
    "budget_exceeded": 403,
    "provider_unavailable": 503,
    "copyrighted_material": 422,
    "upload_too_large": 413,
    "internal_error": 500,
}
assert set(HTTP_STATUS) == set(STUDIO_ERROR_CODES), "errors.py and the contract's error codes have drifted apart"


class StudioError(Exception):
    """A refusal or failure with one of the contract's error codes."""

    def __init__(self, code: str, message: str, *, status: int | None = None):
        if code not in HTTP_STATUS:
            raise ValueError(f"unknown error code {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status if status is not None else HTTP_STATUS[code]

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message}
