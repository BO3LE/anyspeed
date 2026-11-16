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
| `ai-logs/` | **Separate git repository** (ignored here): AI log collector, log store, and the log viewer site. |
| `data/` | Raw datasets and weights. Git-ignored, re-downloadable. |

## Rules

- `docs/API_CONTRACT.md` is the source of truth between web and API. Change it first.
- `docs/DESIGN_BRIEF.md` holds the visual tokens for both sites.
- The API runtime must stay light: **no TensorFlow, no SciPy, no ffmpeg** in `services/api` requirements. TensorFlow is only used offline in `pipeline/parity_test.py`.
- The PeakNetFP port in `services/api/anyspeed/peaknet/` is adapted from the authors' code (CC BY-NC-SA 4.0) — keep the attribution header and keep it numerically identical to the reference (`pipeline/parity_test.py` must pass).
- The API never stores user audio.
- Every number shown on the site comes from the API, the evaluation output, or a cited paper. No invented figures.

## Commands

```bash
conda activate anyspeed                      # Python 3.11 env (tensorflow, faiss, sox, ffmpeg)
cd services/api && uvicorn app.main:app --reload --port 8000
cd services/api && pytest -q
cd apps/web && npm run dev                   # http://localhost:3000
cd ai-logs && node collector/export.mjs      # refresh the AI log store from Claude Code transcripts
```
