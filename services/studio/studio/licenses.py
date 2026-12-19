"""Does a licence allow a changed version of the recording?

A persona singing a song is a modified version of it. A library track with a No-Derivatives
licence is never a source (contract, section 3), and neither is a track whose licence the Studio
cannot show to allow changes.

Measured on ``services/api/data/tracks.json`` (500 tracks): 213 allow changes, 241 are
No-Derivatives, 46 are unverified (44 "Public Domain / Sound Recording Common Law Protection",
1 "Noncommercial Sampling Plus", 1 custom licence). The unverified ones are refused until the team
clears them by listing their licence URL in ``STUDIO_EXTRA_ALLOWED_LICENSES``.
"""
from __future__ import annotations

import re

ALLOWS, FORBIDS, UNVERIFIED = "allows", "forbids", "unverified"

# Creative Commons licences without the ND element, and the public-domain tools.
_ALLOWING_URL = re.compile(
    r"^https?://creativecommons\.org/(licenses/(by|by-sa|by-nc|by-nc-sa|publicdomain)/|publicdomain/(zero|mark)/)", re.IGNORECASE)
_ND_URL = re.compile(r"creativecommons\.org/licenses/[a-z+\-]*\bnd\b", re.IGNORECASE)


def _states_no_derivatives(text: str) -> bool:
    squeezed = re.sub(r"[^a-z]", "", text.lower())
    if "noderiv" in squeezed:                               # NoDerivatives, No Derivative Works, NoDerivs
        return True
    return bool(re.search(r"(?<![a-z])nd(?![a-z])", text.lower()))     # the ND element, as in "CC BY-NC-ND 4.0"


def classify(name: str | None, url: str | None, *, extra_allowed: tuple[str, ...] = ()) -> tuple[str, str]:
    """Return (verdict, reason) for a library track's licence. The verdict is allows, forbids or unverified."""
    name, url = (name or "").strip(), (url or "").strip()
    if _ND_URL.search(url) or _states_no_derivatives(name):
        return FORBIDS, f"its licence ({name or url}) does not allow modified versions"
    if any(url.startswith(prefix) for prefix in extra_allowed if prefix):
        return ALLOWS, "cleared by the team (STUDIO_EXTRA_ALLOWED_LICENSES)"
    if _ALLOWING_URL.match(url):
        return ALLOWS, "a Creative Commons licence without the No-Derivatives element"
    return UNVERIFIED, f"its licence ({name or url or 'none stated'}) is not one the Studio can show to allow modified versions"


def upload_forbids_changes(statement: str) -> bool:
    """For a recording someone hands over: only an explicit No-Derivatives statement is refused.

    The uploader states the licence; the Studio cannot check it, and says so in docs/STUDIO.md.
    """
    return _states_no_derivatives(statement) or bool(_ND_URL.search(statement))
