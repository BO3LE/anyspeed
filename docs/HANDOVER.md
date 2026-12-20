# Handover assessment

Written 20 December 2026 on the branch `phase-7-completion`, from the code and a real test run on a
Windows machine ([`TEST_REPORT.md`](TEST_REPORT.md)), not from what the older documents claim. Where a
claim could not be checked here it is in section 5.

## 1. Implemented (code exists and its tests pass)

- **Recognition**: Classic and PeakNetFP engines, Faiss search, speed estimate, calibrated decision,
  API with limits and history (`services/api`, 93 tests). Both engines answer on 500 library tracks
  with the shipped indexes and weights; verified live through `/health` here.
- **Pitch search** around the unchanged network (`anyspeed/pitch_search.py`, `pitch.py`,
  `pitch_profiles.npz`).
- **Website**: Identify, Speed Lab, Evaluation, Library, History, About, Stage. Build, types, lint and
  282 unit tests pass.
- **Studio** (`services/studio`): cut, licence check, job queue, cache, credit ledger with cap and
  reserve, local-DSP voice, mock voice, mix, mouth shapes, demo pack writer, account reader
  (329 tests with the fake ElevenLabs server).
- **Maqam engine** (`packages/maqam`, 99 tests): five maqamat with quarter tones, tonic-uncertainty report, tonic fix (`MAQAM_ENGINE.md` 4.6.1), tonic by name. On full mixes it is still uncertain on 236 of 244 library excerpts, truthfully: Demucs is not installed here, so it has not been measured on separated vocals.
- **Visemes**, **shared contract** (Python and TypeScript mirror), four generated `.glb` characters
  and posters, avatar generators with tests.
- **ElevenLabs provider code** (`providers/elevenlabs.py`, 466 lines): request building, errors,
  retries, ledger. Exercised against a local fake only.
- **Demo launcher** `scripts/stage-demo.sh`, now working on Windows (Git Bash) as well as macOS.

## 2. Partly implemented

- **Vocal separation**: the Demucs worker and its integration are real, but the environment is
  optional and absent by default. Without it a song goes through whole and the performance warns.
  The 3 real-model tests are skipped unless it is installed.
- **ElevenLabs conversion**: code complete and live-ready (voice design, trial and account scripts, runbook, provenance label), **never run against the real service; no real conversion exists yet**. All performances here (36 regenerated, local DSP) are labelled `local-dsp`. All four personas have
  `voice_id: null` and `voice_design.status: "not designed"`, so even with a key the live path refuses
  (`elevenlabs.py:345`). The designed voices still have to be made on the ElevenLabs site.
- **Studio fallbacks**: if the maqam or visemes package cannot be imported, `studio/stages.py` silently uses a
  stand-in (`/health` shows `stand-in`). Here the real packages load (`maqam 0.1.0`, `visemes 1.0.0`), so
  an environment missing `-e packages/maqam` would still start but give worse output.
- **Pitch robustness**: found by trying shifts around a network trained on time-stretch only;
  weak at extreme speed-and-pitch combinations (see `RESULTS.md` section 7).
- **Contract versions**: Stage, Studio and packages share contract 1.3; the doc and both mirrors must
  be changed together by hand (no generator).
- **Character licence**, **team names** in `PRESENTATION.md`: left blank on purpose for the team.

## 3. Genuinely missing

- A pitch-robust model (retraining with pitch augmentation); distractor tracks for paper-comparable top-1.
- Seed-VC or any second real voice converter (only a "not installed" provider slot exists).
- Shared history store (code path exists, no Redis connected).
- Any Arabic text-to-sung-voice path beyond voice conversion of an existing vocal.
- Automated browser tests: the Stage rehearsals in Chromium/WebKit are described in `STATUS.md` but no
  Playwright (or similar) suite is in the repository, so they cannot be re-run from git.
- Any CI configuration for tests (none found in the repository).
- Firefox, Safari, iPhone checks; real-microphone checks.

## 4. Only on the previous developer's machine

- The **24 prepared performances** of the previous machine (this machine has 36 regenerated local-DSP ones in the same git-ignored places) and the **demo pack** (`apps/web/public/stage/pack`,
  `services/studio/var/`): git-ignored, absent here. They are reproducible only by running the Studio
  with the same songs, personas and maqamat (24 songs "picked at random", so not exactly reproducible).
- `data/` (raw datasets, TensorFlow checkpoints, evaluation inputs); the `ai-logs/` repository (separate).
- The Demucs environment and weights (`.venv-separation`, `models/`).
- The conda env `anyspeed` with TensorFlow 2.15 (parity test, evaluation rebuild).
- Library previews were also only local, but they are freely downloadable (see `SETUP.md`) and were
  fetched here into `data/library/previews/` (500 files).
- Measured timings and latencies in `STATUS.md` (macOS Apple Silicon, headless browsers). Windows CPU
  numbers will differ; the Studio suite took 7 min here.

## 5. Needs credentials or a human

- **ElevenLabs**: a free-plan account, a key typed into `services/studio/.env` by the owner, designed
  voices for four personas, and the owner's go-ahead before any call spends credits.
- **Listening**: nobody has judged a separated vocal, the local voice, a retuned excerpt, or lip-sync
  against sound. The maqam output needs a listener who knows the maqamat; the engine reports an uncertain
  tonic on every song it was measured on.
- **Real devices**: microphone on phones and laptops, Safari, Firefox, an iPhone.
- **Publishing**: deploying, merging, publishing a demo pack, the characters' licence, team names.
