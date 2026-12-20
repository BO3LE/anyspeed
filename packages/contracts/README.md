# anyspeed-contracts

The shared data structures of the persona studio, as Python dataclasses. Standard library only.

The source of truth is [`docs/STUDIO_CONTRACT.md`](../../docs/STUDIO_CONTRACT.md); this package and
`apps/web/src/lib/stage/contract.ts` mirror it. Change the document first, then both mirrors.

```bash
pip install -e packages/contracts        # into your own virtualenv
python -m pytest -q packages/contracts
```
