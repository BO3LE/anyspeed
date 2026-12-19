"""Error codes of the Studio's HTTP API (docs/STUDIO_CONTRACT.md, section 5)."""
from __future__ import annotations

# code -> HTTP status. `internal_error` is not in the contract's list; it is what the recognition
# API uses for an unexpected failure, and it is listed under "Contract change requests" in docs/STUDIO.md.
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
