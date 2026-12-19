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
- [x] Pitch search around the unchanged PeakNetFP network (`anyspeed/pitch_search.py`, our own addition): a pitch-shifted clip is found by undoing the shift and asking the network again; the response says how the result was reached. Not deployed yet (it is on the `persona/phase-2-pitch-search` branch).

### Web app (`apps/web/`)
- [x] Identify (microphone or file) with the side-by-side result and detected speed.
- [x] Explanatory plots: constellation, match scatter with fitted line, offset histogram.
- [x] Speed Lab: stretch 0.5×–2× with an optional pitch shift (−6 to +6 semitones, free or linked to the speed like a record), identify, 15-speed sweep.
- [x] Evaluation dashboard, Library, History, About.
- [x] Responsive (phone and laptop), keyboard accessible, reduced-motion aware.
- [x] Deployed; checked end to end on the live site in Chromium and WebKit (upload → identify; Speed Lab at 1.35× and the 15-speed sweep).

### Evaluation
- [x] 15 speeds × 5 clip lengths × 2,000 queries, both engines (300,000 answers), **on the paper's own published stretched files** (checksum verified against Zenodo).
- [x] Threshold calibration from unknown-song scores; the pitch-search margin is calibrated the same way, in the same run.
- [x] Speed × pitch benchmark on all 500 tracks: 7 speeds × 11 pitch shifts × 3 clip lengths, both engines, queries made from the full-rate previews ([RESULTS.md](RESULTS.md) §7).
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
| Shared history across devices | Needs a small Redis store (Upstash) connected to the API project; the code path exists and is tested with a fake | 10 minutes once the store is added |
| Team names in the contribution table | Only the team can fill this in | `docs/PRESENTATION.md` |
| A pitch-robust model | The pitch search finds pitch-shifted clips by trying shifts around the unchanged network ([RESULTS.md](RESULTS.md) §7); the network itself still saw time-stretch only. Retraining it with pitch augmentation is the real fix | Training data and compute |
| Distractor tracks (a larger database) | Would make top-1 numbers comparable with the paper; needs tens of GB of audio | — |

## Known limits

- A song outside the library is wrongly reported as found about 1–2 % of the time (measured: 0.85–2.2 % for PeakNetFP, of which the pitch search adds up to 0.5; 0.35–1.45 % for Classic). That rate is a design choice of the calibration, not a bug.
- The speed read-out needs at least 5 s of audio.
- Pitch: the search covers −7 to +7 semitones and clips of 3 s and more, and is weakest where an extreme speed meets the opposite extreme pitch (2× with −6 st, 0.5× with +6 st): undoing the shift there leaves a tempo outside the network's 0.5×–2× range. Measured on 10 s clips ([RESULTS.md](RESULTS.md) §7): 97.1 % identified on average where the combined change stays inside that range (59 of 70 shifted cells), 67.6 % outside it, 16.8 % in the worst cell (2× with −6 st). Shorter clips are harder: 68.2 % of 5 s clips and 32.9 % of 3 s clips on average. A clip it runs for costs up to eight PeakNetFP passes instead of one. It was measured on software-shifted copies of the library's own recordings, not through a microphone. The Classic engine has no pitch search.
- PeakNetFP is slower than Classic (about 0.4 s against 0.03 s per 10 s clip on the deployed API).
- The first request after a quiet period is slower (the API loads its indexes).
- The published log is redacted automatically; redaction is best-effort, so a session that handled something sensitive should be read before it is published.
