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
```

The AI build log (every prompt, response and agent run) lives in a **separate
repository** with its own website, as the course requires.

## Run it locally

```bash
# 1. API  (Python 3.11+)
cd services/api
pip install -e ".[dev]"
uvicorn app.main:app --port 8000        # http://localhost:8000/docs
pytest -q                               # 54 tests, no dataset needed

# 2. Website  (Node 20+)
cd apps/web
npm install
npm run dev                             # http://localhost:3000  (proxies /engine/* to :8000)
```

The API ships with its indexes and the model weights (13 MB in
`services/api/data/`), so it answers real queries straight after install.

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

## Licences

MIT for our own code. The PeakNetFP port is CC BY-NC-SA 4.0 like the authors'
code it is adapted from; weights, test set and music keep their own licences.
See [`NOTICE.md`](NOTICE.md). Non-commercial, educational use.
