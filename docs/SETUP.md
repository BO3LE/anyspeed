# Setup on a fresh machine (Windows, macOS, Linux)

Everything here is free software. Nothing needs an account or a key. The commands run in Git Bash
on Windows and in any shell on macOS and Linux (virtualenv paths differ; both are shown).

| Tool | Version | Windows | macOS / Linux |
|---|---|---|---|
| Python | 3.11 | python.org installer | `brew install python@3.11` or your distribution |
| Node | 20+ (tested on 24) | nvm-windows or nodejs.org | `brew install node` or nvm |
| ffmpeg | any recent | `winget install Gyan.FFmpeg` (open a new shell afterwards) | `brew install ffmpeg` / `apt install ffmpeg` |
| Git, curl | | Git for Windows (gives Git Bash and curl) | preinstalled |

The Studio reads audio files through ffmpeg (`services/studio/studio/audio.py`); the web app and the
recognition API do not need it.

## 1. Environments

The virtualenv interpreter is `.venv/bin/python` on macOS and Linux and `.venv/Scripts/python.exe`
on Windows. Below, `PY` stands for that path.

```bash
# Website
cd apps/web && npm ci                                   # about 1 minute

# Recognition API (its own venv; pinned numpy 1.26.4 and faiss-cpu)
python -m venv services/api/.venv
services/api/.venv/Scripts/python -m pip install -e "services/api[dev]"      # Windows
# services/api/.venv/bin/python -m pip install -e "services/api[dev]"        # macOS / Linux

# Studio and the three packages (maqam, visemes, contracts); also runs the avatar tests
python -m venv services/studio/.venv
cd services/studio
.venv/Scripts/python -m pip install -r requirements-dev.txt -e ../../packages/contracts -e ../../packages/maqam -e ../../packages/visemes
```

If `pip` times out on a slow line, repeat with `--default-timeout 60`.

## 2. Data that is not in git

| Item | Needed for | How to get it (free) |
|---|---|---|
| `services/api/data/*` (indexes, weights, pitch profiles) | recognition | in the repository |
| Library previews, 500 mp3 (about 170 MB) | Studio performances from library songs | `data/library/previews/` (git-ignored). Download from the public blob store, one file per track in `services/api/data/tracks.json` (`audio_file`): `https://jciww4wlveblspet.public.blob.vercel-storage.com/previews/<audio_file>`. On Windows use `curl --ssl-no-revoke` if curl reports `CRYPT_E_REVOCATION_OFFLINE`. |
| Demucs weights and `.venv-separation` (about 0.9 GB) | real vocal separation; without it a song is passed through whole | `python -m venv services/studio/.venv-separation`, install `requirements-separation.txt` (use the CPU wheel index of PyTorch), then `separation/worker.py fetch --models-dir models`. Optional. |
| Demo pack (24 prepared performances) | the offline demo set | `python -m studio.pack --out ../../apps/web/public/stage/pack` after making performances; not recoverable from git. |
| ElevenLabs key and designed voices | live voice conversion | the team's own free account; see `services/studio/ELEVENLABS_SETUP.md`. Not needed for anything below. |
| Blender | rebuilding the 3D characters (the `.glb` files are already in git) | blender.org, free |
| Full evaluation data (`data/raw`, TensorFlow env) | re-running the pipeline | Zenodo, see README "Rebuild everything" |

## 3. Run the demo

```bash
bash scripts/stage-demo.sh            # Studio :8100, recognition API :8000, website :3000; nothing can be spent
bash scripts/stage-demo.sh --dev      # website in dev mode, no build
```

Open <http://localhost:3000/stage>. Ctrl+C stops all three. Logs: `services/studio/var/demo-logs/`.

The script finds the interpreters itself (`bin/` or `Scripts/`):

- Studio: `services/studio/.venv`.
- Recognition API: `$ANYSPEED_PYTHON`, else `services/api/.venv`, else the old conda path. If none
  exists, the API is skipped (the Stage does not need it).
- Ports 3000, 8000 and 8100 must be free (checked with `lsof`, `netstat` or `/dev/tcp`).
- On Windows it stops processes with `taskkill /T`, because a venv's `python.exe` starts a child.
- `--live` switches ElevenLabs on. Do not use it without the owner's approval and a key in
  `services/studio/.env`.

`.gitattributes` forces LF line endings for `*.sh`; with `core.autocrlf=true` a CRLF script fails in bash.

## 4. Tests, types, lint, build

```bash
cd apps/web && npx vitest run && npx tsc --noEmit && npx eslint && npx next build
cd services/api && .venv/Scripts/python -m pytest -q
cd services/studio && .venv/Scripts/python -m pytest -q                       # 306 + 3 skipped
cd services/studio && .venv/Scripts/python -m pytest -q ../../packages/maqam ../../packages/visemes ../../packages/contracts ../../assets/avatars/tests
```

Results from a real run are in [`TEST_REPORT.md`](TEST_REPORT.md).

## 5. Environment variables

None are required. The Studio's settings are listed in `docs/STUDIO.md` section 2. The website reads
`API_URL`, `NEXT_PUBLIC_API_MOCK`, `NEXT_PUBLIC_STUDIO_URL`, `NEXT_PUBLIC_STAGE_INDEX_URL` (the demo
script sets them). `ELEVENLABS_API_KEY` is read from `services/studio/.env` only; never create it
without the owner.
