# Phase 7: portable setup, maqam tonic fix, ElevenLabs live-ready, honest labels

Draft pull request text for `phase-7-completion` into `main`. Not opened.

## Summary

Makes the project run and be checked on a fresh Windows or macOS machine, fixes the maqam engine calling
every real song "unsure", and prepares the first real ElevenLabs conversion without making it. **No
ElevenLabs call was made and no credit was spent.** Every performance produced here is local DSP and is
labelled so.

## What changed

- **Setup and handover**: `docs/SETUP.md`, `scripts/stage-demo.sh` working in Git Bash, `.gitattributes`, `docs/HANDOVER.md` (what is implemented, partial, missing), `docs/TEST_REPORT.md`.
- **Maqam tonic fix** (contract 1.3): the tonic fit bar now follows the looseness of the notes; the tonic can be named by hand (`tonic_note`). Before and after in `packages/maqam/results/tonic-*.md`; `MAQAM_ENGINE.md` section 4.6.1. Library excerpts reported unsure: 240 of 244 down to 236 of 244 (whole mixes, no separation).
- **ElevenLabs live-ready**: voice-design, trial and account scripts with dry runs and credit gates, key-redaction tests, `docs/ELEVENLABS_RUNBOOK.md`, a fake server that mirrors the real headers.
- **Provenance**: every performance carries `provenance.label` (`elevenlabs-live`, `elevenlabs-cached`, `local-dsp`, `mock`; `simulated: true` for fake-server output). The website prefers it (`apps/web/src/lib/stage/origin.ts`) and never shows ElevenLabs unless it says so and the provider agrees. The field is typed on the website only; adding it to `STUDIO_CONTRACT.md` and the Python mirror is still a change request (`STUDIO.md` section 15).
- **Stage fixes**: Git Bash pack path, song list overflow on narrow screens, honest audio-source labels.
- **Documents**: `STATUS.md`, `HANDOVER.md`, `README.md` refreshed; slide plan with speaker notes in `docs/PRESENTATION.md` (previous version kept as `PRESENTATION_backup_2026-12-20.md`); `docs/AI_USAGE.md`.

## Test results (Windows 11, Python 3.11, Node 24, CPU only)

| Suite | Result |
|---|---|
| Website (vitest) | 282 passed |
| Studio | 329 passed, 3 skipped (real Demucs) |
| Recognition API | 93 passed |
| Maqam | 99 passed |
| Visemes | 27 passed |
| Contracts | 22 passed |
| Avatars | 20 passed |
| tsc, eslint | clean |
| next build | success |

Not run: real Demucs tests, TensorFlow parity test, evaluation pipeline, other browsers, anything real at ElevenLabs.

## Still needs humans

- **ElevenLabs**: a Free-plan account, a restricted key typed into `services/studio/.env`, designed voices for the four personas (`voice_id` is `null` today), and approval of each credit-spending step; then the first real run (`docs/ELEVENLABS_RUNBOOK.md`, about 350 credits). The presentation has a placeholder slide for the result.
- **Demucs and disk**: install the separation environment (about 900 MB; this machine had about 2 GB free) and run the 3 skipped tests; re-measure the tonic on separated vocals.
- **Listening evaluation**: nobody has heard the separated vocal, the local voice, a retuned excerpt, or the lip sync; the maqam output needs a listener who knows the maqamat (`docs/LISTENING_EVAL.md`).
- **Devices**: Safari, Firefox, an iPhone, real microphones.
- Team names in the presentation, the characters' licence, publishing a demo pack, merging and deploying.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
