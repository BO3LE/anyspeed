"""AnySpeed maqam engine: recolour a sung melody to the intervals of an Arabic maqam.

The five functions of docs/STUDIO_CONTRACT.md, section 4::

    maqam.list_maqamat(flavour="nominal") -> list[MaqamSpec]
    maqam.extract_pitch(vocal, sample_rate, *, hop_s=0.01) -> PitchTrack
    maqam.detect_tonic(pitch) -> (tonic_hz, source_mode)
    maqam.segment_notes(pitch, *, tonic_hz=None) -> list[Note]
    maqam.retune(vocal, sample_rate, maqam_id, *, tonic_hz=None, flavour="nominal", pitch=None) -> MaqamResult

and, beyond the contract, ``maqam.drone`` (a tonic-and-fifth drone to sit under the vocal),
``maqam.flavours``, ``maqam.parse_tonic`` (a tonic given by hand as Hz or as a note name) and the two-step form ``maqam.analyse`` / ``maqam.apply`` for recolouring one
vocal to several maqamat. How it works and what it cannot do: docs/MAQAM_ENGINE.md.
"""
from __future__ import annotations

from anyspeed_contracts import MaqamResult, MaqamSpec, Note, PitchTrack

from . import pitch as _pitch
from . import specs as _specs
from .drone import drone
from .engine import Analysis, analyse, apply, retonic, retune
from .notes import segment_notes
from .specs import flavours
from .tonic import detect_tonic, parse_tonic

__version__ = "0.1.0"

__all__ = ["Analysis", "MaqamResult", "MaqamSpec", "Note", "PitchTrack", "analyse", "apply", "detect_tonic", "drone",
           "extract_pitch", "flavours", "list_maqamat", "parse_tonic", "retonic", "retune", "segment_notes"]


def list_maqamat(flavour: str = "nominal") -> list[MaqamSpec]:
    """The five maqamat with their interval tables in ``flavour`` (see ``maqam.flavours()``)."""
    return _specs.list_maqamat(flavour)


def extract_pitch(vocal, sample_rate: int, *, hop_s: float = 0.01) -> PitchTrack:
    """Pitch curve of a mono vocal: one value every ``hop_s`` seconds, 0 where unvoiced, with the level of each frame."""
    return _pitch.estimate(vocal, sample_rate, hop_s=hop_s)
