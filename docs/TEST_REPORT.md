# Test report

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
