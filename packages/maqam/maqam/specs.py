"""The interval tables: maqamat as data, with named flavours.

Nothing here is computed from a rule such as "a quarter-tone is 50 cents". Every degree is a
number in ``data/maqamat.json`` with the source it was read from. A flavour may define only
some maqamat; the others fall back along its ``base`` chain, and the spec that comes back
carries the name of the flavour its numbers really belong to.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from anyspeed_contracts import MAQAM_IDS, ContractError, MaqamSpec

__all__ = ["DEFAULT_FLAVOUR", "SourceMode", "flavours", "get_maqam", "list_maqamat", "source_modes", "source_of"]

DEFAULT_FLAVOUR = "nominal"
TABLES_SCHEMA = "anyspeed.maqam.tables/1"


@dataclass(frozen=True)
class SourceMode:
    """A scale the source vocal may be in: seven degrees, plus chromatic notes that still
    belong to one of them (``alternates``: cents above the tonic -> degree index)."""

    id: str
    degrees_cents: tuple[float, ...]
    alternates: tuple[tuple[float, int], ...] = ()

    def candidates(self) -> tuple[tuple[float, int], ...]:
        """Every (cents, degree index) a note may be assigned to, within one octave, sorted."""
        own = tuple((float(c), i) for i, c in enumerate(self.degrees_cents))
        return tuple(sorted(own + self.alternates))


@lru_cache(maxsize=1)
def _tables() -> dict:
    text = resources.files("maqam").joinpath("data/maqamat.json").read_text(encoding="utf-8")
    data = json.loads(text)
    if data.get("schema") != TABLES_SCHEMA:
        raise ContractError(f"expected schema {TABLES_SCHEMA!r}, got {data.get('schema')!r}")
    return data


def flavours() -> dict[str, str]:
    """The flavours on offer: name -> what it is and where it comes from."""
    return {name: entry["description"] for name, entry in _tables()["flavours"].items()}


def _resolve(maqam_id: str, flavour: str) -> tuple[str, dict]:
    """Walk the flavour's base chain to the first one that defines this maqam."""
    table = _tables()["flavours"]
    if flavour not in table:
        raise KeyError(f"unknown flavour {flavour!r}; known: {', '.join(table)}")
    seen = []
    name: str | None = flavour
    while name is not None:
        if name in seen:
            raise ContractError(f"flavour bases form a loop: {seen + [name]}")
        seen.append(name)
        entry = table[name]
        if maqam_id in entry["degrees"]:
            return name, entry["degrees"][maqam_id]
        name = entry.get("base")
    raise KeyError(f"no flavour from {flavour!r} down defines maqam {maqam_id!r}")


def get_maqam(maqam_id: str, flavour: str = DEFAULT_FLAVOUR) -> MaqamSpec:
    """One maqam in one flavour. ``spec.flavour`` names the flavour the degrees come from,
    which is the requested one unless it had to fall back."""
    if maqam_id not in MAQAM_IDS:
        raise KeyError(f"unknown maqam {maqam_id!r}; known: {', '.join(MAQAM_IDS)}")
    used, row = _resolve(maqam_id, flavour)
    meta = _tables()["maqamat"][maqam_id]
    return MaqamSpec(id=maqam_id, name=meta["name"], degrees_cents=tuple(float(c) for c in row["cents"]),
                     backing=meta["backing"], flavour=used)


def source_of(maqam_id: str, flavour: str = DEFAULT_FLAVOUR) -> str:
    """Where the degrees of this maqam in this flavour were read from."""
    return _resolve(maqam_id, flavour)[1]["source"]


def list_maqamat(flavour: str = DEFAULT_FLAVOUR) -> list[MaqamSpec]:
    """The five maqamat in contract order, each in ``flavour`` (or the flavour it falls back to)."""
    return [get_maqam(maqam_id, flavour) for maqam_id in MAQAM_IDS]


def ghammaz_degree(maqam_id: str) -> int:
    """Index of the degree the lower jins ends on (the second tonal centre of the maqam)."""
    return int(_tables()["maqamat"][maqam_id]["ghammaz_degree"])


@lru_cache(maxsize=1)
def source_modes() -> dict[str, SourceMode]:
    """Scales a source vocal may be in: major, minor and the five maqamat (nominal degrees)."""
    raw = _tables()["source_modes"]
    modes: dict[str, SourceMode] = {}
    for mode_id in ("major", "minor"):
        entry = raw[mode_id]
        alternates = tuple(sorted((float(c), int(d)) for c, d in entry["alternates"].items()))
        modes[mode_id] = SourceMode(mode_id, tuple(float(c) for c in entry["cents"]), alternates)
    for maqam_id in MAQAM_IDS:
        modes[maqam_id] = SourceMode(maqam_id, get_maqam(maqam_id, DEFAULT_FLAVOUR).degrees_cents)
    return modes
