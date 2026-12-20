# AnySpeed — what is done, what remains

Last updated 20 December 2026. Measured numbers are in [`RESULTS.md`](RESULTS.md),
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

### Personas, maqam and the Stage (phases 1–6 merged into `main` on 20 December 2026; the Phase 7 work below is on the branch `phase-7-completion`, not yet merged)

Plan and scope: [`PERSONA_ROADMAP.md`](PERSONA_ROADMAP.md). Details and measurements of each part:
[`STUDIO.md`](STUDIO.md), [`AVATARS.md`](AVATARS.md), [`MAQAM_ENGINE.md`](MAQAM_ENGINE.md).

- [x] Shared contract 1.3 (1.3 adds the tonic chosen by note name; `STUDIO_CONTRACT.md`), in Python (`packages/contracts`) and TypeScript.
- [x] Four invented personas (Rashed, Layan, Zayn, Nova) with a generated 3D character each. No real person's voice or likeness.
- [x] Studio (`services/studio`, local only): cut → separate (Demucs) → voice → maqam → mix → mouth shapes; cache, credit ledger with a monthly cap and a reserve, licence check, local voice as fall-back. ElevenLabs is wired, live-ready and tested against a fake server only: **no live call has been made, no credit spent, and no real conversion exists yet.** Every performance on this machine is local DSP (or a synthesiser sample), labelled so.
- [x] Maqam engine (`packages/maqam`): Nahawand, Hijaz, Rast, Bayati, Saba with quarter tones; it tells the user when it is unsure of the tonic, and the tonic can be set by hand.
- [x] Stage (`/stage`): persona picker, songs, maqam versions, player, origin badge (live, cached, local, mock), song licence with its link, the ElevenLabs credit on converted voices, the engine's notices in plain words.
- [x] Studio panel on the Stage (laptop only): library song, own recording or test tone; maqam and tonic; credit meter; a cost shown and confirmed before anything is sent; "use the local voice" on every failure.
- [x] New: the whole journey on one page. Search the eligible songs, hear the original, choose the excerpt, persona and maqam, generate, then switch between the result and the original. The song follows when another persona is chosen.
- [x] New: `scripts/stage-demo.sh` starts everything on the laptop with one command and keeps it awake. Rehearsed on the production build with every address outside the laptop blocked: the prepared set (24 performances of 5 songs, with their originals) played in full in Chromium and WebKit, and in Chromium also with the Studio unreachable.
- [x] New: 24 songs picked at random from the eligible ones, across all personas and maqamat, all finished, in at most 7.9 s each. Nine of them had almost no singing, so every eligible song was measured once: 125 have singing and are listed first, 88 are marked as having little.
- [x] Demo pack (`python -m studio.pack`): the public site plays a folder of performances with no Studio. If the pack cannot be read, the site says so and plays its shipped samples.
- [x] The 3D code (one file, 985 KB; 257 KB as served) and the models are requested on `/stage` only. Checked page by page on the production build: the seven other pages fetch neither.
- [x] Checked on the production build in Chromium and in WebKit (Safari's engine), desktop, phone size and reduced motion: sound starts on the click or tap, switching persona keeps singing (25–31 ms to the new character), no sideways scroll at 375 and 390 px, every control reachable by keyboard with a visible focus ring.
- [x] Time to the first playable performance, cold: 1.1–1.4 s in Chromium and 0.24 s in WebKit on this machine; 2.1 s in Chromium on a simulated 10 Mbit/s line with 40 ms delay. First character on screen: 2.2–2.5 s, 1.1 s and 3.7 s. (Headless browsers, 20 December 2026.)
- [x] Rehearsal of the live demo against the fake ElevenLabs on this machine: cost confirmed → converted → the same request again is served from the cache and costs nothing → with the fake stopped ("network off") the cached one still plays and a new request is sung by the local voice with a notice. No error; the page contacted this machine only.
- [x] Tests (final run on Windows, 20 December 2026, [`TEST_REPORT.md`](TEST_REPORT.md)): website 282, Studio 329 (3 skipped), recognition API 93, maqam 99, mouth shapes 27, contract 22, avatars 20.

### Phase 7 (branch `phase-7-completion`, 20 December 2026)

- [x] Portable setup for Windows and macOS ([`SETUP.md`](SETUP.md)); `scripts/stage-demo.sh` runs in Git Bash. Handover assessment: [`HANDOVER.md`](HANDOVER.md).
- [x] **Maqam tonic fix** ([`MAQAM_ENGINE.md`](MAQAM_ENGINE.md) section 4.6.1): the acceptance bar for the tonic fit had been set on near-perfect synthetic vocals, so real songs were all called uncertain. It now falls with the measured looseness of the notes; on synthetic vocals sung 25 cents out of tune false alarms fell from 6 of 20 right answers to 1. Library excerpts reported uncertain: 236 of 244, down from 240. **Still uncertain on full mixes:** Demucs is not installed on this machine (disk), so the library songs reach the engine as whole mixes, and there the tonic agrees between two halves of a song only about half the time. Not yet measured on separated vocals.
- [x] Tonic can be named by hand (contract 1.3, `tonic_note`).
- [x] 36 performances regenerated locally with the local DSP voice (3 songs x 4 personas x 3 versions), in the git-ignored demo pack. Not ElevenLabs.
- [x] ElevenLabs **live-ready, not run**: voice design, trial and account scripts, key-redaction tests, a runbook ([`ELEVENLABS_RUNBOOK.md`](ELEVENLABS_RUNBOOK.md)). All four personas still have `voice_id: null` until the owner designs the voices.
- [x] Provenance label on every performance (`performance.provenance.label`); the Stage prefers it and never shows ElevenLabs unless it says so.
- [x] Stage fixes: Git Bash pack path, song list on narrow screens, honest audio-source labels.
- [x] Listening form and samples for the maqam output ([`LISTENING_EVAL.md`](LISTENING_EVAL.md)); nobody has listened yet.

### Documentation
- [x] System design, API contract, design brief, implementation plan, results, presentation pack.
- [x] Persona roadmap, Studio contract, Studio, avatars and maqam engine documents; `NOTICE.md` covers the new packages, weights, assets and the ElevenLabs credit.

## Remaining

| Item | Why it is not done | Effort |
|---|---|---|
| Real microphone test on phones and laptops | Needs physical devices. Checked so far, in headless browsers against the live site: file upload and the Speed Lab pass in Chromium and in the Safari engine (WebKit, desktop and iPhone profile); the microphone path ran only with a synthetic audio source | 1–2 hours of testing |
| Shared history across devices | Needs a small Redis store (Upstash) connected to the API project; the code path exists and is tested with a fake | 10 minutes once the store is added |
| Team names in the contribution table | Only the team can fill this in | `docs/PRESENTATION.md` |
| A real ElevenLabs conversion | Needs the team's free account (no card) and a key typed into `services/studio/.env`; every credit-spending step needs the owner's go-ahead. Until then every performance is local-voice or a synthesiser sample, and labelled so | [`services/studio/ELEVENLABS_SETUP.md`](../services/studio/ELEVENLABS_SETUP.md) |
| Listening | Nobody has yet judged by ear a separated vocal, the local voice, or a retuned excerpt; a listener who knows the maqamat is needed for the five maqamat | — |
| The Stage on Firefox, on Safari itself and on an iPhone | Firefox is not installed here; WebKit is Safari's engine but not Safari, and a real phone adds the lock screen and the silent switch | 15 minutes with the devices |
| Publishing a demo pack, merging and deploying the new work | Derived audio and deployment are the owner's decisions | — |
| Licence for the character models and posters | For the team to choose | `NOTICE.md` |
| Slide deck and AI log for the persona work | The deck is the slide plan in [`PRESENTATION.md`](PRESENTATION.md) (no `.pptx` is in the repository); the AI usage for this phase is in [`AI_USAGE.md`](AI_USAGE.md); the published log site is read before it is published | — |
| A pitch-robust model | The pitch search finds pitch-shifted clips by trying shifts around the unchanged network ([RESULTS.md](RESULTS.md) §7); the network itself still saw time-stretch only. Retraining it with pitch augmentation is the real fix | Training data and compute |
| Distractor tracks (a larger database) | Would make top-1 numbers comparable with the paper; needs tens of GB of audio | — |

## Known limits

- A song outside the library is wrongly reported as found about 1–2 % of the time (measured: 0.85–2.2 % for PeakNetFP, of which the pitch search adds up to 0.5; 0.35–1.45 % for Classic). That rate is a design choice of the calibration, not a bug.
- The speed read-out needs at least 5 s of audio.
- A maqam version moves each sung note onto the maqam's intervals; the melody's path, phrases and modulations stay the original song's. On four library songs the retuned notes lie on average 5–25 cents from the degrees asked for, and the engine called the tonic uncertain on every one (these were whole mixes, since Demucs is not installed here; after the tonic fix 236 of 244 library excerpts are still uncertain); nobody has judged the result by ear.
- The local voice changes the timbre of the separated vocal with signal processing. It is not a voice conversion and is never labelled as one.
- The Studio works from the 30-second preview of a library song, and only on the 213 of 500 tracks whose licence allows changes.
- The browser remembers which performances the Studio made (the last 12). A Studio restart forgets its job list, so they are no longer listed on the Stage; their files stay on disk and can be put in a pack.
- The first character takes longer than the first sound because the largest model is 4.1 MB (1.8 MB as served).
- Pitch: the search covers −7 to +7 semitones and clips of 3 s and more, and is weakest where an extreme speed meets the opposite extreme pitch (2× with −6 st, 0.5× with +6 st): undoing the shift there leaves a tempo outside the network's 0.5×–2× range. Measured on 10 s clips ([RESULTS.md](RESULTS.md) §7): 97.1 % identified on average where the combined change stays inside that range (59 of 70 shifted cells), 67.6 % outside it, 16.8 % in the worst cell (2× with −6 st). Shorter clips are harder: 68.2 % of 5 s clips and 32.9 % of 3 s clips on average. A clip it runs for costs up to eight PeakNetFP passes instead of one. It was measured on software-shifted copies of the library's own recordings, not through a microphone. The Classic engine has no pitch search.
- PeakNetFP is slower than Classic (about 0.4 s against 0.03 s per 10 s clip on the deployed API).
- The first request after a quiet period is slower (the API loads its indexes).
- The published log is redacted automatically; redaction is best-effort, so a session that handled something sensitive should be read before it is published.
