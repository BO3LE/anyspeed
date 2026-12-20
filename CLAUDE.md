# AnySpeed

Song recognition that still works when the song is sped up or slowed down
(0.5×–2×). Course project for *Selected Topics in CS*. It puts two papers side
by side on the same clip:

- **Classic engine** — Shazam-style peak-pair hashing (Wang, 2003/2006). The baseline; it breaks under speed change.
- **PeakNetFP engine** — the ISMIR 2025 model (Cortès-Sebastià et al.), run with the authors' trained weights.

## Layout

| path | what |
|---|---|
| `services/api/` | FastAPI recognition API. `anyspeed/` is the engine package (NumPy only at runtime). |
| `apps/web/` | Next.js public website. |
| `pipeline/` | Offline jobs: fetch data, build indexes, run the evaluation, TensorFlow parity test. |
| `docs/` | Plan, system design, API contract, design brief, presentation pack. |
| `services/studio/` | The persona Studio: local-only FastAPI service on 127.0.0.1:8100. Never deployed. Its own virtualenv (`.venv`). |
| `packages/` | `contracts` (shared types, Python), `maqam` (retuning engine: NumPy, SciPy, pyworld), `visemes` (mouth shapes). |
| `personas/` | The four invented performers (`persona.json`, `voice.json`, `avatar.json`). |
| `assets/avatars/` | Blender scripts that generate the four characters and posters. |
| `ai-logs/` | **Separate git repository** (ignored here): AI log collector, log store, and the log viewer site. |
| `data/` | Raw datasets and weights. Git-ignored, re-downloadable. |

## Rules

- `docs/API_CONTRACT.md` is the source of truth between web and API. Change it first.
- `docs/DESIGN_BRIEF.md` holds the visual tokens for both sites.
- The API runtime must stay light: **no TensorFlow, no SciPy, no ffmpeg** in `services/api` requirements. TensorFlow is only used offline in `pipeline/parity_test.py`.
- The pitch search (`services/api/anyspeed/pitch_search.py`) is our own addition around the unchanged network. Never present it as part of the paper; Classic stays as published, with no pitch search.
- The PeakNetFP port in `services/api/anyspeed/peaknet/` is adapted from the authors' code (CC BY-NC-SA 4.0) — keep the attribution header and keep it numerically identical to the reference (`pipeline/parity_test.py` must pass).
- The API never stores user audio.
- `docs/STUDIO_CONTRACT.md` is the source of truth between the Studio, the Stage and the engines; `apps/web/src/lib/stage/contract.ts` mirrors `packages/contracts`. Change the document first, then both.
- Personas are original, invented characters. Never imitate a real person's voice or likeness.
- **ElevenLabs credits:** never make a live call or spend credits without the user's explicit approval for that action. The key lives only in `services/studio/.env`, typed by the user; never print, copy or commit it. Tests use the fake server in `services/studio/tests/fake_elevenlabs.py`.
- The Studio is laptop-only: the public site must work without it (`NEXT_PUBLIC_STUDIO_URL` unset) and must not download the 3D code or models on any page but `/stage`.
- Sound on the Stage starts inside the click or tap (`apps/web/src/lib/stage/playback.ts`), with one `<audio>` element that is never remounted. Safari and iPhones refuse anything else.
- The Studio refuses songs whose licence forbids changes or could not be verified. Do not work around it.
- Every number shown on the site comes from the API, the evaluation output, or a cited paper. No invented figures.

## Commands

```bash
conda activate anyspeed                      # Python 3.11 env (tensorflow, faiss, sox, ffmpeg)
cd services/api && uvicorn app.main:app --reload --port 8000
cd services/api && pytest -q
cd apps/web && npm run dev                   # http://localhost:3000
cd ai-logs && node collector/export.mjs      # refresh the AI log store from Claude Code transcripts
cd services/studio && .venv/bin/python -m studio             # the Studio, http://127.0.0.1:8100 (live conversion off unless STUDIO_ELEVENLABS_LIVE=1)
cd services/studio && .venv/bin/python -m pytest -q          # also: packages/contracts, packages/maqam, packages/visemes, assets/avatars/tests with the same python
cd apps/web && NEXT_PUBLIC_STUDIO_URL=http://127.0.0.1:8100 npm run dev   # the Stage with the Studio panel
cd apps/web && npx vitest run && npx tsc --noEmit && npx eslint
cd services/studio && .venv/bin/python -m studio.pack --out ../../apps/web/public/stage/pack   # demo pack (git-ignored); publishing it is the user's decision
```

## Deployments

| What | URL | Vercel project (root) |
|---|---|---|
| Website | https://anyspeed.vercel.app | `anyspeed` (`apps/web`) |
| API | https://anyspeed-api.vercel.app | `anyspeed-api` (`services/api`, Frankfurt) |
| AI build log | https://anyspeed-ai-logs.vercel.app | `anyspeed-ai-logs` (`site`, in the logs repo) |

- Pushing `main` redeploys the website and the API. `API_URL` is read by the website **at build time**.
- Song previews live in the Vercel Blob store `anyspeed-previews`; the API gets their base URL from `AUDIO_BASE_URL`.
- The AI log refreshes locally after every turn (hook in `.claude/settings.json`). To publish it: `cd ai-logs && npm run publish-logs`.

## After changing an engine

1. `python pipeline/build_index.py …` if fingerprints change.
2. `python pipeline/evaluate.py …` — this also recalibrates the decision thresholds and the pitch-search margin in `services/api/data/index_meta.json`.
3. `python pipeline/eval_speed_pitch.py …` — the speed × pitch benchmark; run it after step 2, because it measures the API as calibrated. Writes `apps/web/public/data/evaluation_matrix.json`.
4. `python pipeline/make_results_md.py … --matrix apps/web/public/data/evaluation_matrix.json` — regenerates `docs/RESULTS.md`; never type results by hand.
5. `pytest -q` in `services/api`, then push.
