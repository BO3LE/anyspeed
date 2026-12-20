# Test report

## Final validation (20 December 2026, end of Phase 7)

Same machine and commands as below, run after the last change (the website now prefers `provenance.label`).
Nothing failed. No commit was made by the agent that ran this.

| Suite | Result | Previous run (below) |
|---|---|---|
| Website, `npx vitest run` | **282 passed** (26 files) | 277 |
| Studio, `.venv/Scripts/python -m pytest -rs` | **329 passed, 3 skipped** (the 3 real-Demucs tests) | 306 + 3 skipped |
| Recognition API, `pytest -q` | **93 passed** (1 warning) | 93 |
| Maqam engine | **99 passed** | 81 |
| Mouth shapes (visemes) | **27 passed** | 27 |
| Shared contract | **22 passed** | 21 |
| Avatars | **20 passed** | 20 |
| `npx tsc --noEmit` | clean | clean |
| `npx eslint` | clean | clean |
| `npx next build` | success, 13 static pages plus `/mock-audio/[id]` | success |

Not run, as before: the 3 real-separation tests (Demucs not installed, little disk), `pipeline/parity_test.py`
(needs TensorFlow 2.15 and the authors' checkpoint), the evaluation pipeline, browser tests in other
browsers, anything against the real ElevenLabs service (none exists on this machine).

# Earlier runs on this branch

Run on 20 December 2026, Windows 11, Python 3.11.9, Node 24, CPU only, branch `phase-7-completion`
(from `main` at 5da6e00). Commands are from `docs/SETUP.md`; "reported" is `docs/STATUS.md`.

| Suite | Command (from the folder) | Reported | Actual | Time |
|---|---|---|---|---|
| Website | `apps/web`: `npx vitest run` | 275 | **275 passed** (26 files) | 4 s |
| Studio | `services/studio`: `.venv/Scripts/python -m pytest -rs` | 306 + 3 skipped | **306 passed, 3 skipped** | 7 min 18 s |
| Recognition API | `services/api`: `.venv/Scripts/python -m pytest -q` | 93 | **93 passed** (1 warning: starlette TestClient wants `httpx2`) | 1 min 46 s |
| Maqam engine | `services/studio`: `.venv/Scripts/python -m pytest -q ../../packages/maqam` | 81 | **81 passed** | 1 min 52 s |
| Mouth shapes (visemes) | same, `packages/visemes` | 27 | **27 passed** | 4 s |
| Shared contract | same, `packages/contracts` | 21 | **21 passed** | 0.1 s |
| Avatars | same, `assets/avatars/tests` | 20 | **20 passed** | 9 s |

The 3 skipped tests (`services/studio/tests/test_separation_real.py:56, :70, :91`) run the real Demucs
model; they need `STUDIO_TEST_REAL_SEPARATION=1` and the separation environment, which is not installed.

| Check | Command | Result |
|---|---|---|
| Typecheck | `npx tsc --noEmit` | clean, exit 0 |
| Lint | `npx eslint` | clean, exit 0 |
| Production build | `npx next build` (Next 16.4.6) | success; 13 static pages and `/mock-audio/[id]` |
| Demo startup | `bash scripts/stage-demo.sh` (Git Bash) | Studio `/health` ok (live off), API `/health` ok (500 tracks, both engines ready), `/stage` HTTP 200; TERM stops all three ports |

No failures. Not run: the 3 real-separation tests, `pipeline/parity_test.py` (needs TensorFlow 2.15 and the
authors' checkpoint under `data/`), the evaluation pipeline, browser tests (Chromium/WebKit), anything
with ElevenLabs. Studio tests passed on Windows with no code change; two small portability changes
were made to startup (see below) and the config tests were re-run.

## Windows portability changes

- `scripts/stage-demo.sh`: finds `bin/python` or `Scripts/python.exe`; API venv at `services/api/.venv`;
  port check without `lsof`; tree kill with `taskkill`; LF endings.
- `.gitattributes`: `*.sh text eol=lf`.
- `services/studio/studio/config.py`: default Demucs interpreter is `.venv-separation/Scripts/python.exe`
  when it exists (previously only `bin/python`).
- Not changed (macOS-only, harmless elsewhere): `caffeinate` is skipped when absent. Docs still show
  `/Applications/anaconda3/...` in `services/studio/README.md`, `docs/STUDIO.md` and `requirements-separation.txt`.

## Stage journey, provenance labels, offline and phone widths (20 December 2026)

Driven with Playwright (playwright-core from a scratch folder outside the repository, the cached Chromium only), against `scripts/stage-demo.sh` (no `--live`, no ElevenLabs key). Not repeated in Safari, Firefox or on an iPhone.

- **Demucs**: not installed. Free disk was 2.1 GB, under the 3 GB floor set for this task, so the separation environment was not downloaded and the 3 real-model tests stay skipped. Every performance warns "The song was not separated into stems" (shown in the UI).
- **Performances** (local DSP, git-ignored, in `services/studio/var/` and the pack `apps/web/public/stage/pack`, 36 performances, 93 MB): songs 036553, 024520, 020094 (licences allow changes; sung share above 0.87), personas rashed, layan, zayn, nova, as sung, nahawand and hijaz.
- **Journey** (Chromium, 1280 px): search "shine", pick song, play the original excerpt (0:03.5 to 0:18.5), Generate, progress steps, Rashed sings (mouth open, "SINGING"), compare switch to the original and back, switch persona and maqam while playing (position kept), replay. No console errors.
- **Provenance label** (`lib/stage/origin.ts`): "ElevenLabs (live)", "ElevenLabs (cached)", "Local DSP", "MOCK (synthetic)". A performance whose provider is not ElevenLabs is never labelled or credited as ElevenLabs. Unit tests added in `origin.test.ts`. The label is taken from `origin`, checked against `provider`; a dedicated provenance field can replace it in `describeOrigin`.
- **Studio stopped**: the Stage shows "The Studio is not running ... The performances below still play without it", the pack still plays and compares.
- **Missing assets** (requests answered 404): audio shows "This audio could not be loaded"; a persona whose mouth tracks are missing shows "There is no performance for Layan yet" and "9 performances could not be read and are left out". No crash.
- **Phone width** (375 px emulated viewport, simulated only): no page overflow.
- **Bugs fixed**: (1) `stage-demo.sh` on Windows: Git Bash turned `NEXT_PUBLIC_STAGE_INDEX_URL=/stage/pack/index.json` into `C:/Program Files/Git/stage/...`, so the pack was silently ignored and the built-in MOCK samples played; fixed with `MSYS2_ENV_CONV_EXCL`. (2) Song list rows: a long licence name pushed the list sideways (clipped on desktop, 368 px of horizontal scroll at 375 px); fixed in `TrackBrowser.tsx`.
- **Checks**: vitest 277 passed (26 files), tsc clean, eslint clean, `next build` passes.
