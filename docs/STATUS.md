# AnySpeed — what is done, what remains

Last updated 16 November 2026. Measured numbers are in [`RESULTS.md`](RESULTS.md),
which is generated from the result files.

## Live

| | URL |
|---|---|
| App | <https://anyspeed.vercel.app> |
| Recognition API | <https://anyspeed-api.vercel.app> · reference at `/docs` |
| AI build log | <https://anyspeed-ai-logs.vercel.app> |

## Done

### Research
- [x] Both papers read in full; every parameter traced to the paper or to the authors' code.
- [x] Confirmed the PeakNetFP authors published code, trained weights and their test set.

### Engines (`services/api/anyspeed/`)
- [x] **Classic** — constellation peaks, `(f1, f2, Δt)` hashes, sorted 64-bit index, offset histogram.
- [x] **PeakNetFP** — mel front end, peak point clouds, PointNet++ forward pass in NumPy, authors' weights.
- [x] **Parity test** against the authors' TensorFlow code on real music — passes.
- [x] Faiss IVF-PQ search with song-level line fitting; **speed estimate** from the slope.
- [x] Found / not-found decision calibrated per clip length.
- [x] 54 automated tests.

### Data (`pipeline/`)
- [x] Library: the paper's 500 FMA test clips (4.17 hours), with title, artist, genre, licence and link for every track.
- [x] Both indexes built: 2,828,598 hashes; 29,500 fingerprints.
- [x] Full-quality previews for all 500 tracks, hosted on object storage.

### API (`services/api/app/`)
- [x] Identify, tracks, evaluation, history, stats, health — all per `API_CONTRACT.md`.
- [x] Input limits, uniform errors, rate limiting, structured request log; no audio is stored.
- [x] Deployed; production returns the same fingerprints as the offline pipeline.

### Web app (`apps/web/`)
- [x] Identify (microphone or file) with the side-by-side result and detected speed.
- [x] Explanatory plots: constellation, match scatter with fitted line, offset histogram.
- [x] Speed Lab: pitch-preserving stretch 0.5×–2×, identify, 15-speed sweep.
- [x] Evaluation dashboard, Library, History, About.
- [x] Responsive (phone and laptop), keyboard accessible, reduced-motion aware.
- [x] Deployed; checked end to end on the live site in Chromium and WebKit (upload → identify; Speed Lab at 1.35× and the 15-speed sweep).

### Evaluation
- [x] 15 speeds × 5 clip lengths × 2,000 queries, both engines (300,000 answers).
- [x] Threshold calibration from unknown-song scores.
- [x] Simulated microphone-path check (loudspeaker, room, noise).

### AI logs (`ai-logs/`, separate repository)
- [x] Automatic capture after every AI turn (Claude Code hook → collector).
- [x] Redaction of paths, e-mail addresses, tokens, account ids, with a leak self-check and 35 tests.
- [x] Separate repository and separate website: overview, conversations, agents and their timeline, search, raw downloads.

### Documentation
- [x] System design, API contract, design brief, implementation plan, results, presentation pack.

## Remaining

| Item | Why it is not done | Effort |
|---|---|---|
| Real microphone test on phones and laptops | Needs physical devices. Checked so far, in headless browsers against the live site: file upload and the Speed Lab pass in Chromium and in the Safari engine (WebKit, desktop and iPhone profile); the microphone path ran only with a synthetic audio source | 1–2 hours of testing |
| Evaluation on the paper's own pre-stretched files | 3.5 GB download on a slow connection; our queries are made with the same tool (SoX `tempo`) from the same clips | Download + 20 min run: `pipeline/evaluate.py --stretch-dir …` |
| Shared history across devices | Needs a small Redis store (Upstash) connected to the API project; the code path exists and is tested with a fake | 10 minutes once the store is added |
| Team names in the contribution table | Only the team can fill this in | `docs/PRESENTATION.md` |
| Pitch-shifted audio | Out of scope — the paper's own future work | — |
| Distractor tracks (a larger database) | Would make top-1 numbers comparable with the paper; needs tens of GB of audio | — |

## Known limits

- A song outside the library is wrongly reported as found about 1–2 % of the time (measured: 0.8–2.1 % for PeakNetFP, 0.4–1.5 % for Classic). That rate is a design choice of the calibration, not a bug.
- The speed read-out needs at least 5 s of audio.
- PeakNetFP is slower than Classic (about 0.4 s against 0.03 s per 10 s clip on the deployed API).
- The first request after a quiet period is slower (the API loads its indexes).
- The published log is redacted automatically; redaction is best-effort, so a session that handled something sensitive should be read before it is published.
