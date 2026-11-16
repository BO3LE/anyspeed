"""PeakNetFP engine.

NumPy port of the inference path of PeakNetFP:

    G. Cortes-Sebastia, B. Martin, E. Molina, X. Serra, R. Hennequin,
    "PeakNetFP: Peak-based Neural Audio Fingerprinting Robust to Extreme Time
    Stretching", ISMIR 2025.  arXiv:2506.21086

Adapted from the authors' TensorFlow implementation
(https://github.com/guillemcortes/peaknetfp, CC BY-NC-SA 4.0) and run with the
authors' published checkpoint (https://doi.org/10.5281/zenodo.15782389, MIT).
The files in this package are therefore shared under CC BY-NC-SA 4.0 as well.

``pipeline/parity_test.py`` checks this port against the original TensorFlow
code on real audio.
"""

from .frontend import NPEAKS, extract_peaks, melspectrogram, segment_audio
from .model import PeakNetFP
from .search import PeakNetConfig, PeakNetIndex

__all__ = [
    "NPEAKS",
    "PeakNetConfig",
    "PeakNetFP",
    "PeakNetIndex",
    "extract_peaks",
    "melspectrogram",
    "segment_audio",
]
