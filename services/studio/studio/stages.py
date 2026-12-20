"""Which implementation each replaceable stage uses.

The maqam engine (Phase 5) and the viseme analyser (Phase 4) are separate packages. If one can be
imported it is used; otherwise the Studio's stand-in with the same signature is. Nothing has to be
configured: installing the package next to the Studio is enough.
"""
from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass
from types import ModuleType
from typing import Any

from .standins import maqam_standin, visemes_standin

log = logging.getLogger("studio.stages")

STAND_IN = "stand-in"


@dataclass(frozen=True)
class Stage:
    label: str               # what GET /health reports
    impl: Any                # the module (or object) holding the stage's functions

    @property
    def is_stand_in(self) -> bool:
        return self.label == STAND_IN


def _load(module_name: str, required: tuple[str, ...], stand_in: ModuleType) -> Stage:
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        return Stage(STAND_IN, stand_in)
    except Exception as exc:                                   # noqa: BLE001 - a broken package must not take the Studio down
        log.warning("the %s package could not be imported (%s); using the stand-in", module_name, type(exc).__name__)
        return Stage(STAND_IN, stand_in)
    missing = [name for name in required if not callable(getattr(module, name, None))]
    if missing:
        log.warning("the %s package lacks %s; using the stand-in", module_name, ", ".join(missing))
        return Stage(STAND_IN, stand_in)
    version = getattr(module, "__version__", None)
    return Stage(f"{module_name} {version}" if version else module_name, module)


def load_maqam() -> Stage:
    """``packages/maqam`` if importable, else the stand-in (no retuning)."""
    return _load("maqam", ("list_maqamat", "extract_pitch", "retune"), maqam_standin)


def load_visemes() -> Stage:
    """``packages/visemes`` if importable, else the stand-in (open and close from loudness)."""
    return _load("visemes", ("analyse",), visemes_standin)
