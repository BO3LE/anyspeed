# AnySpeed Studio

The local service behind the singing personas. It binds to `127.0.0.1`, is never deployed, and as
shipped cannot spend an ElevenLabs credit: live conversion is off and there is no key.

```bash
/Applications/anaconda3/envs/anyspeed/bin/python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt -e ../../packages/contracts
.venv/bin/python -m pytest
.venv/bin/python -m studio          # http://127.0.0.1:8100
.venv/bin/python -m studio personas # the persona folders and what each still needs
```

Optional: real vocal separation for library songs (Demucs, in its own environment; about 0.9 GB
with the weights). Without it a song is passed through whole and the performance says so.

```bash
/Applications/anaconda3/envs/anyspeed/bin/python -m venv .venv-separation
.venv-separation/bin/pip install -r requirements-separation.txt
.venv-separation/bin/python separation/worker.py fetch --models-dir models
```

| Document | What it is |
|---|---|
| [`docs/STUDIO.md`](../../docs/STUDIO.md) | Everything about the service: configuration, API, pipeline, what is real and what was measured |
| [`ELEVENLABS_SETUP.md`](ELEVENLABS_SETUP.md) | The ElevenLabs account, key, voices, first live call, ledger and changing a key, step by step |
| [`SEED_VC.md`](SEED_VC.md) | Seed-VC on Apple Silicon: what was found and the decision it leaves (nothing installed) |
| [`docs/STUDIO_CONTRACT.md`](../../docs/STUDIO_CONTRACT.md) | The contract the service implements (version 1.1) |

A key is never pasted into a chat, a ticket, a commit or a log, and a key that has been exposed
anywhere is revoked and replaced before any use.
