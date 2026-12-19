"""Vocal separation: song -> vocals, drums, bass, other.

The contract's signature is ``Separator.separate(mix, sample_rate) -> dict[str, ndarray]``. Today
the Studio ships a pass-through separator that treats its input as a clean vocal. The Demucs
adapter is an interface only: PyTorch and Demucs are a download of about 3 GB (contract, section 1)
that needs the user's approval, so nothing here imports them.
"""
from __future__ import annotations

import importlib.util
from typing import Protocol, runtime_checkable

import numpy as np

STEMS = ("vocals", "drums", "bass", "other")


@runtime_checkable
class Separator(Protocol):
    name: str            # what GET /health reports for the "separate" stage
    heavy: bool          # True when separating takes real computing (estimates then skip it)

    def available(self) -> bool: ...

    def separate(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray]: ...


class PassThroughSeparator:
    """Treats the input as a clean, unaccompanied vocal. The other stems are silence."""

    name = "pass-through"
    heavy = False

    def available(self) -> bool:
        return True

    def separate(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray]:
        vocal = np.ascontiguousarray(np.asarray(mix, dtype=np.float32).reshape(-1))
        silence = np.zeros_like(vocal)
        return {"vocals": vocal, "drums": silence, "bass": silence.copy(), "other": silence.copy()}


class DemucsSeparator:
    """Where Demucs ``htdemucs`` will go. Not implemented: the interface and the plan only.

    When PyTorch and Demucs have been approved and installed into the Studio's virtualenv, this
    class has to: resample the mono input to the model's rate and channel count, run the model once
    on the excerpt, sum each returned source to mono, resample it back to ``sample_rate``, and
    return the four stems under the names in ``STEMS``, each exactly as long as the input.
    """

    name = "demucs-htdemucs"
    heavy = True

    def available(self) -> bool:
        return False                                  # even if the package is present: the adapter is not written

    @staticmethod
    def package_installed() -> bool:
        return importlib.util.find_spec("demucs") is not None and importlib.util.find_spec("torch") is not None

    def separate(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray]:
        raise NotImplementedError("the Demucs adapter is an interface only; see docs/STUDIO.md")


def build_separator(choice: str) -> Separator:
    """The separator to use. A request for Demucs falls back to pass-through until the adapter exists."""
    if choice == "demucs":
        candidate = DemucsSeparator()
        if candidate.available():
            return candidate
    return PassThroughSeparator()
