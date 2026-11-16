# Third-party material

AnySpeed is a non-commercial course project. Most of the repository is MIT
licensed (see `LICENSE`). The parts below come from other people's work and
keep their licences.

## PeakNetFP — code (CC BY-NC-SA 4.0)

`services/api/anyspeed/peaknet/` is a NumPy port of the inference path of

> G. Cortès-Sebastià, B. Martin, E. Molina, X. Serra, R. Hennequin,
> "PeakNetFP: Peak-based Neural Audio Fingerprinting Robust to Extreme Time
> Stretching", Proc. ISMIR 2025. arXiv:2506.21086

adapted from the authors' implementation at
<https://github.com/guillemcortes/peaknetfp>, which is licensed
**Creative Commons Attribution-NonCommercial-ShareAlike 4.0**. Those files are
therefore shared under the same licence: keep the attribution, do not use them
commercially, and share changes alike. `pipeline/parity_test.py` runs the
original code for comparison but does not include it.

## PeakNetFP — trained weights (MIT)

`services/api/data/peaknet_weights.npz` is converted from the authors'
checkpoint, "PeakNetFP checkpoints", <https://doi.org/10.5281/zenodo.15782389>
(MIT licence). The Faiss index and fingerprint database in the same folder are
computed with those weights.

## PeakNetFP time-stretched test set (CC BY-SA 4.0)

The song library (500 clips) and the evaluation queries come from
"PeakNetFP time-stretched test dataset",
<https://doi.org/10.5281/zenodo.15646861> (CC BY-SA 4.0), itself derived from
the neural-audio-fp dataset (Chang et al., ICASSP 2021). The audio is not in
this repository.

## Free Music Archive tracks (Creative Commons, per track)

Every library track comes from the Free Music Archive via the FMA dataset
(Defferrard et al., ISMIR 2017). Each track has its own Creative Commons
licence; `services/api/data/tracks.json` records the licence name, the licence
URL and the track's FMA page, and the app shows them next to every track.

## The Classic engine

`services/api/anyspeed/classic.py` is our own implementation (MIT) of the
algorithm published in A. Wang, "An Industrial-Strength Audio Search
Algorithm", ISMIR 2003, and "The Shazam Music Recognition Service",
Communications of the ACM 49(8), 2006. It is not Shazam's code.
