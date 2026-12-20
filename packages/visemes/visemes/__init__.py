"""Mouth-shape and expression tracks from a sung vocal.

The one entry point the Studio calls (docs/STUDIO_CONTRACT.md, section 4)::

    visemes.analyse(vocal, sample_rate, *, pitch=None) -> (VisemeTrack, ExpressionTrack)
"""
from .analyser import EXPRESSION_HOP_S, HOP_S, Settings, analyse

__all__ = ["analyse", "Settings", "HOP_S", "EXPRESSION_HOP_S"]
__version__ = "1.0.0"
