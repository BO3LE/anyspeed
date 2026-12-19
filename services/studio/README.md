# AnySpeed Studio

The local service behind the singing personas. It binds to `127.0.0.1`, is never deployed, and as
shipped cannot spend an ElevenLabs credit: live conversion is off and there is no key.

```bash
/Applications/anaconda3/envs/anyspeed/bin/python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt -e ../../packages/contracts
.venv/bin/python -m pytest
.venv/bin/python -m studio          # http://127.0.0.1:8100
```

Everything else is in [`docs/STUDIO.md`](../../docs/STUDIO.md); the contract it implements is
[`docs/STUDIO_CONTRACT.md`](../../docs/STUDIO_CONTRACT.md).
