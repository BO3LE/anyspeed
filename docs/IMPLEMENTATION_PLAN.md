# AnySpeed — implementation plan, A to Z

How the research was turned into a deployed product. Each phase lists what it
delivers and how we know it is done. Current state of every item is in
[`STATUS.md`](STATUS.md).

## Starting point

- A slide deck promising six features: Identify, side-by-side result, speed
  detection, Speed Lab, evaluation dashboard, library & history.
- Two papers: Shazam (Wang 2003 / CACM 2006) and PeakNetFP (ISMIR 2025).
- Course requirements: logs of everything sent to the AI and what came back,
  stored separately; a separate website showing them and the agents used;
  be able to say how many services there are, what is done and what remains,
  and who did what.

## Phase 0 — Research and feasibility

| Step | Outcome |
|---|---|
| Read both papers in full | Algorithm of each engine pinned down, including every parameter the papers give |
| Read the PeakNetFP authors' code | Parameters the paper omits (sample rate, STFT, mel bands, peak ordering, network details) taken from `config/peaknetfp.yaml` and the model code |
| Check what the authors released | Code (CC BY-NC-SA 4.0), trained checkpoint (MIT), 500-clip stretched test set (CC BY-SA 4.0) — so no training is needed |
| Decide the runtime | The model is 169k weights with no batch-norm → port the forward pass to NumPy, verify against TensorFlow, deploy without TensorFlow |

**Done when:** every later phase has a known data source and a known algorithm. ✔

## Phase 1 — Foundations

- Repository layout (`services/api`, `apps/web`, `pipeline`, `docs`), `CLAUDE.md`.
- Python environment with SoX, ffmpeg, Faiss and (offline only) TensorFlow.
- `docs/API_CONTRACT.md` — the interface the web app and API are both built against.
- `docs/DESIGN_BRIEF.md` — shared visual tokens for both websites.

**Done when:** two people (or agents) can build the web app and the API in
parallel without talking. ✔

## Phase 2 — Engines

| Step | File | Check |
|---|---|---|
| Audio I/O without ffmpeg: WAV decoder, windowed-sinc resampler | `anyspeed/audio.py` | unit tests: round-trip, 5 sample rates, aliasing rejected |
| Classic: constellation → hashes → sorted index → offset histogram | `anyspeed/classic.py` | finds noisy, offset excerpts; unrelated audio scores below threshold |
| PeakNetFP front end: segments → mel → peaks | `anyspeed/peaknet/frontend.py` | parity with the authors' TensorFlow layer |
| PeakNetFP network: PointNet++ forward pass | `anyspeed/peaknet/model.py` | parity; 169,296 parameters |
| Search: Faiss IVF-PQ, song-level line fit, speed estimate | `anyspeed/peaknet/search.py` | synthetic line recovery tests; evaluation |
| Weight conversion and parity test | `pipeline/convert_weights.py`, `pipeline/parity_test.py` | report in `docs/parity_report.json` |

**Done when:** the parity test passes on real music and the unit tests pass. ✔

## Phase 3 — Data

1. Download the paper's test set from Zenodo with a resumable range downloader
   (`pipeline/fetch_ranges.py`) — the 500 unstretched clips first.
2. Join FMA metadata (title, artist, album, genre, licence, links) by track id
   → `tracks.json` (`pipeline/build_library.py`).
3. Fingerprint the library with both engines → `classic_index.npz`,
   `peaknet_db.npz`, `peaknet.faiss` (`pipeline/build_index.py`).
4. Full-quality previews: the same 30 s excerpts from the FMA archive,
   re-encoded for the web (`pipeline/make_previews.py`) and uploaded to object
   storage (`pipeline/node/upload_previews.mjs`).

**Done when:** the API can load the indexes and every track has metadata and a preview.

## Phase 4 — API

- FastAPI app implementing the contract: identify, tracks, eval, history, stats, health.
- Uniform error shape, input limits, rate limiting, structured request log.
- Optional run-history store behind an interface (Redis over REST).
- Test suite covering every endpoint and error path.

**Done when:** tests pass and a real clip is identified through HTTP. ✔

## Phase 5 — Web app

Pages: Home, Identify, Speed Lab, Evaluation, Library, History, About.
In-browser audio: microphone capture with processing disabled, decode, 8 kHz
resample, WAV encoding, offline time-stretch. Visual explanations built from
the API's debug data (constellation, match scatter, fitted line, histogram).

**Done when:** every feature in the slides works against the real API on a
phone-sized and a laptop-sized screen.

## Phase 6 — Evaluation

- `pipeline/evaluate.py`: 15 speeds × 5 clip lengths × 2,000 queries, both engines.
- Threshold calibration from wrong-track scores.
- `pipeline/robustness_check.py`: simulated microphone path (not in the paper).
- Results served by the API and drawn by the dashboard.

**Done when:** `eval.json` is generated and the dashboard shows it. ✔ (run on the paper's own stretched files)

## Phase 7 — AI logs

- Collector: Claude Code hook → transcript → redaction → JSON log store.
- Separate repository for the store.
- Separate website: overview counts, conversation ("sent → received"), agents
  and their activity timeline, raw downloads.

**Done when:** a new AI turn appears on the log site without manual steps
beyond a push.

## Phase 8 — Deployment

| Piece | Where |
|---|---|
| Recognition API | Vercel (Python function, Frankfurt) |
| Web app | Vercel |
| AI log website | Vercel, separate project |
| Audio previews | Vercel Blob |
| Source | two GitHub repositories |

Then test in production: health, a real identification at a non-standard
speed, the main pages on a phone-sized viewport.

**Done when:** the public URLs work end to end.

## Phase 9 — Presentation pack

- Service inventory (how many, what each does).
- Done / remaining, with measured results.
- Contribution map per workstream.
- 7–10 minute demo script.

## How the work was split (agents)

| Agent | Scope |
|---|---|
| Lead | Research, architecture, both engines, pipeline, API, deployment, docs |
| Frontend agent | The whole web app, against the API contract |
| AI-log agent | Collector, redaction, log store format, log website |
| QA / review | Tests and a review pass before release |

The log website shows the exact prompt each agent was given and what it
returned.

## Risks that were identified, and what happened

| Risk | Mitigation | Outcome |
|---|---|---|
| No pretrained PeakNetFP weights | Checked Zenodo before designing | Weights exist (MIT) |
| TensorFlow too heavy for hosting | NumPy port + parity test | Port matches; API bundle needs only NumPy + Faiss |
| Port silently differs from the original | Stage-by-stage comparison on real audio | Mean cosine 0.999999 over 3,540 segments |
| Slow, unreliable network for 3.5 GB of data | Range-request downloader, fetch only what is needed first | Library built from a 250 MB slice |
| Speed estimate too coarse | Sub-segment refinement of the match line | Within 5 % for ≥ 96 % of 10 s clips |
| Microphone audio differs from the paper's clean test | Simulated speaker/room/noise check; margin-based decision rule | Measured and documented |
| No free database slot | History store optional, browser history as baseline | App works without a database |
