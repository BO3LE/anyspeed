"""AnySpeed recognition engines.

Two engines run on the same clip:

* ``classic``  - Shazam-style peak-pair hashing (Wang, 2003 / CACM 2006).
* ``peaknet``  - PeakNetFP (Cortes-Sebastia et al., ISMIR 2025), the authors'
  trained weights run through a NumPy port of their network.

Runtime dependencies are deliberately small: NumPy and Faiss.
"""

__version__ = "1.0.0"

SAMPLE_RATE = 8000  # both papers work on 8 kHz mono audio
