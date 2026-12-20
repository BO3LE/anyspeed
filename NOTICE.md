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

## The persona studio and the Stage

Everything below was added for the personas, the maqam engine and the Stage. None of it is part
of the recognition API, whose requirements are unchanged.

### ElevenLabs (voice conversion)

The Studio can send a vocal excerpt to ElevenLabs' Voice Changer. Every performance converted that
way carries the credit line **"Voice conversion: elevenlabs.io"**, and the Stage shows it next to
the performance. No ElevenLabs output is in this repository, and as of 20 December 2026 none has
been made: live conversion is off unless the Studio is started with it on, and each request must
also ask for it. The four voices are original, invented characters; none imitates a real person.

### The Studio's Python packages (`services/studio/.venv`, from PyPI, not in the repository)

fastapi 0.168.3 (MIT), uvicorn 0.58.0 (BSD-3-Clause), numpy 2.4.6 (BSD-3-Clause),
soundfile 0.14.0 (BSD-3-Clause) with its bundled libsndfile 1.2.2 (LGPL-2.1),
python-multipart 0.0.37 (Apache-2.0), httpx 0.29.0 (BSD-3-Clause); for tests, pytest 9.2.0 (MIT).

The maqam engine (`packages/maqam`) adds SciPy 1.17.1 (BSD-3-Clause) and pyworld 0.3.5 (MIT),
which contains the WORLD vocoder by Masanori Morise (modified BSD licence). The mouth-shape
analyser (`packages/visemes`) and the shared contract (`packages/contracts`) need NumPy and the
standard library only.

The maqam engine's regional interval tables (`packages/maqam/maqam/data/`) quote cent values read
from Sami Abu Shumays's tuning presets for Ableton Live 12, with attribution; no preset file is in
this repository, and the pages they were read from state no licence for the presets
(`docs/MAQAM_ENGINE.md`, section 2.4).

### Vocal separation (optional, `services/studio/.venv-separation`, not in the repository)

torch 2.16.0 (BSD-3-Clause; its wheel declares bundled parts under Apache-2.0, BSD-2-Clause,
BSL-1.0, ISC, MIT and Zlib) and demucs 4.1.0 (MIT, by Alexandre Défossez), with what Demucs brings
along: safetensors 0.8.0 and huggingface_hub 2.8.0 (Apache-2.0), julius 0.2.8, einops 0.8.2 and
PyYAML 6.0.5 (MIT), lameenc 1.9.0 (LGPL-3.0-or-later), tqdm 4.70.2 (MPL-2.0 and MIT), and
sphn 0.2.1, whose package metadata states no licence and which was not looked into further.

The `htdemucs` weights are fetched once from the Hugging Face repository `adefossez/HTDemucs`
(revision `cbc8a9b1a87023b7fd74e7b3412e6321c0eab003`, one file of 84,025,440 bytes; the SHA-256 is
recorded in `services/studio/models/htdemucs.json` when they are fetched). That repository states
no licence of its own; Demucs, whose author published them, is MIT. The weights are not in this
repository.

### The website's 3D code

three 0.187.0 (MIT) and @react-three/fiber 9.8.2 (MIT). The reflections on the characters come
from `RoomEnvironment`, which ships with three.js. No other 3D or lip-sync package is used.

### Characters, posters and sample audio (our own)

The four character models (`apps/web/public/models/personas/`), their poster images and the eight
development samples (`apps/web/public/stage/samples/`) are original work, generated by the scripts
in `assets/avatars/` and by our own synthesiser. The samples carry `CC0-1.0` in their manifests.
The team has not yet chosen a licence for the models and the posters.

### Performances made from library songs

A performance made from a Free Music Archive track is a changed version of that track. The Studio
makes one only when the track's licence allows changes (213 of the 500 library tracks; it refuses
the 241 under a no-derivatives licence and the 46 whose licence could not be verified), and each
performance records the song's title, artist, licence and licence link, which the Stage shows.
No such performance is in this repository: a demo pack is built locally with
`python -m studio.pack` and its folder is git-ignored.
