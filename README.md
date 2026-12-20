# AnySpeed

**Song recognition at any speed.** Play a song faster or slower — anywhere from
0.5× to 2× — and AnySpeed still finds it, and tells you how fast it was played.

A course project for *Selected Topics in CS*. It turns two papers into one
working app and runs them side by side on the same clip:

| | Engine | Paper | What happens when the speed changes |
|---|---|---|---|
| ● | **Classic** | A. Wang, *An Industrial-Strength Audio Search Algorithm* (ISMIR 2003) / *The Shazam Music Recognition Service* (CACM 2006) | Breaks: its hashes contain a time difference and its scoring expects the clip and the song to advance together |
| ▲ | **PeakNetFP** | G. Cortès-Sebastià et al., *PeakNetFP: Peak-based Neural Audio Fingerprinting Robust to Extreme Time Stretching* (ISMIR 2025) | Holds: a small PointNet++ turns each second's spectral peaks into a fingerprint that survives stretching |

## What is in the repository

```
services/api/     Recognition API (FastAPI). anyspeed/ holds both engines - NumPy + Faiss only.
apps/web/         The website (Next.js).
pipeline/         Offline jobs: library, indexes, evaluation, TensorFlow parity test, previews.
docs/             System design, API contract, design brief, presentation pack.
services/studio/  The persona Studio: a local-only service that makes a performance (cut, separate, voice, maqam, mix, mouth shapes).
packages/         contracts (shared types), maqam (the retuning engine), visemes (mouth shapes from audio).
personas/         The four invented performers: name, style, voice settings, avatar.
assets/avatars/   Scripts that generate the four 3D characters and their posters.
```

The AI build log (every prompt, response and agent run) lives in a **separate
repository** with its own website, as the course requires.

## Run it locally

On a fresh machine (Windows, macOS or Linux) start with [`docs/SETUP.md`](docs/SETUP.md): tools, environments and the order to run things. The commands below are the short form.

```bash
# 1. API  (Python 3.11+)
cd services/api
pip install -e ".[dev]"
uvicorn app.main:app --port 8000        # http://localhost:8000/docs
pytest -q                               # 93 tests, no dataset needed

# 2. Website  (Node 20+)
cd apps/web
npm install
npm run dev                             # http://localhost:3000  (proxies /engine/* to :8000)
```

The API ships with its indexes and the model weights (13 MB in
`services/api/data/`), so it answers real queries straight after install.

## The Stage and the Studio (personas and maqam)

The **Stage** (`/stage` on the website) shows four invented performers, Rashed, Layan, Zayn and
Nova, singing an excerpt as sung or retuned to a maqam (Nahawand, Hijaz, Rast, Bayati, Saba). The
public site needs nothing but its own files: it plays the samples that ship with it, or a demo
pack. The **Studio** makes new performances. It runs on the presenter's laptop only, is never
deployed, and needs no key to run: without one it uses its local voice.

```bash
# 3. Studio  (local only; its own virtualenv, never the conda env)
cd services/studio
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt -e ../../packages/contracts -e ../../packages/maqam -e ../../packages/visemes
.venv/bin/python -m pytest -q          # 329 tests (3 skipped), no network (Windows: .venv/Scripts/python)
.venv/bin/python -m studio             # http://127.0.0.1:8100

# optional: real vocal separation (a second environment, 810 MB, and 86 MB of weights)
python3.11 -m venv .venv-separation
.venv-separation/bin/pip install -r requirements-separation.txt
.venv-separation/bin/python separation/worker.py fetch --models-dir models

# the whole demo in one command: Studio, recognition API and website (Ctrl+C stops all three)
scripts/stage-demo.sh                  # then open http://localhost:3000/stage; nothing can be spent
scripts/stage-demo.sh --live           # ElevenLabs on for this run; each request still asks first

# a read-only look at the ElevenLabs account behind the key (plan, balance, voices; no credits)
cd services/studio && .venv/bin/python -m studio.account

# or by hand: the website with the Studio panel on the Stage (laptop only)
cd apps/web && NEXT_PUBLIC_STUDIO_URL=http://127.0.0.1:8100 npm run dev

# a demo pack for the public site, from performances the Studio has made
cd services/studio && .venv/bin/python -m studio.pack --out ../../apps/web/public/stage/pack
#   then build the website with NEXT_PUBLIC_STAGE_INDEX_URL=/stage/pack/index.json
```

ElevenLabs converts the voice only when the Studio is started with `STUDIO_ELEVENLABS_LIVE=1`
**and** the presenter ticks the box for that one request and confirms its cost.
[`services/studio/ELEVENLABS_SETUP.md`](services/studio/ELEVENLABS_SETUP.md) is the setup guide;
the key goes in `services/studio/.env` and nowhere else. The 3D characters are rebuilt with
`sh assets/avatars/build_all.sh` (needs Blender).

## Rebuild everything from the sources

```bash
conda create -n anyspeed -c conda-forge python=3.11 sox ffmpeg && conda activate anyspeed
pip install -e "services/api[dev]" "tensorflow==2.15.0" "numpy==1.26.4" librosa pyyaml matplotlib sox && pip install --no-deps kapre==0.3.7

# the paper's test set (500 FMA clips) and FMA metadata
python pipeline/fetch_ranges.py https://zenodo.org/api/records/15646861/files/query_stretch.zip/content data/raw/peaknetfp_testset/query_stretch.zip --prefix query_stretch/tempo-1_000/
python pipeline/build_library.py --zip data/raw/peaknetfp_testset/query_stretch.zip --fma-tracks data/raw/fma_metadata/extracted/raw_tracks.csv --out-audio data/library/wav --out-tracks services/api/data/tracks.json

# the authors' weights -> .npz, then both indexes
python pipeline/convert_weights.py data/raw/peaknetfp_checkpoints/peaknetfp_checkpoints/peaknetfp/ckpt-100 services/api/data/peaknet_weights.npz
python pipeline/build_index.py --tracks services/api/data/tracks.json --audio data/library/wav --out services/api/data

# prove the NumPy port matches the authors' TensorFlow code
python pipeline/parity_test.py --upstream data/upstream/peaknetfp --ckpt data/raw/peaknetfp_checkpoints/peaknetfp_checkpoints/peaknetfp/ckpt-100 --weights services/api/data/peaknet_weights.npz --audio-dir data/library/wav --n-files 60 --report docs/parity_report.json

# evaluation on the paper's own stretched files: 15 speeds x 5 clip lengths x 2,000 queries, both engines.
# It also calibrates the decision thresholds and the pitch-search margin (index_meta.json); about an hour on 12 cores.
python pipeline/fetch_ranges.py https://zenodo.org/api/records/15646861/files/query_stretch.zip/content data/raw/peaknetfp_testset/query_stretch.zip --all --threads 4
python pipeline/extract_testset.py data/raw/peaknetfp_testset/query_stretch.zip data/raw/peaknetfp_testset/query_stretch
python pipeline/evaluate.py --data services/api/data --audio data/library/wav --stretch-dir data/raw/peaknetfp_testset/query_stretch --require-stretch-dir --out services/api/data/eval.json --rows data/eval/rows.npz
python pipeline/robustness_check.py --data services/api/data --audio data/library/wav --tracks 150 --out docs/robustness.json

# beyond the paper: every speed x every pitch shift, all 500 tracks, queries made from the full-rate previews.
# Run it after evaluate.py: it measures the API as calibrated. Needs PYTHONPATH=services/api when this is not the checkout the env installed.
python pipeline/eval_speed_pitch.py --data services/api/data --audio data/library/previews --out apps/web/public/data/evaluation_matrix.json --lengths 3,5,10 --starts 1

python pipeline/make_results_md.py --eval services/api/data/eval.json --parity docs/parity_report.json --robustness docs/robustness.json --matrix apps/web/public/data/evaluation_matrix.json --out docs/RESULTS.md --presentation docs/PRESENTATION.md
```

## Documentation

- [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md) — architecture, services, engines, data, deployment, trade-offs
- [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) — every endpoint and type
- [`docs/DESIGN_BRIEF.md`](docs/DESIGN_BRIEF.md) — visual language of both sites
- [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) — the plan, phase by phase
- [`docs/STATUS.md`](docs/STATUS.md) — what is done, what remains, measured results
- [`docs/PRESENTATION.md`](docs/PRESENTATION.md) — services, contributions, 7–10 minute demo script
- [`docs/PERSONA_ROADMAP.md`](docs/PERSONA_ROADMAP.md) — the persona, voice and maqam plan, phase by phase
- [`docs/STUDIO_CONTRACT.md`](docs/STUDIO_CONTRACT.md) — the types and endpoints shared by the Studio, the Stage and the engines
- [`docs/STUDIO.md`](docs/STUDIO.md), [`docs/AVATARS.md`](docs/AVATARS.md), [`docs/MAQAM_ENGINE.md`](docs/MAQAM_ENGINE.md) — how each part works, what was measured, what is not verified

## Licences

MIT for our own code. The PeakNetFP port is CC BY-NC-SA 4.0 like the authors'
code it is adapted from; weights, test set and music keep their own licences.
A voice converted by ElevenLabs is credited "Voice conversion: elevenlabs.io" wherever it is shown.
See [`NOTICE.md`](NOTICE.md). Non-commercial, educational use.
