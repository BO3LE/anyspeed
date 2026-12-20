# AI usage

The full record (every prompt, response and agent run, redacted) is the AI build log:
<https://anyspeed-ai-logs.vercel.app>, kept in a separate repository (`ai-logs/`), which is not on the
machine this page was written on. This page summarises it by phase and says what the AI did and did not do.
It was written from the git history and the documents, not from the log, so counts of prompts or tokens are
not given here; read them on the log site.

## Earlier phases (1 to 6)

Claude Code agents did most of the writing in every earlier phase: both engines, the NumPy port of the
network, the API, the website, the evaluation, then the Studio, the maqam engine, the avatar generators and
the Stage. Humans chose the goals, approved every merge and deployment, and are the only ones who may spend
ElevenLabs credits. Details are on the log site.

## Phase 7 (branch `phase-7-completion`, 20 December 2026)

| Work | Done by | What it produced | What a human still has to do |
|---|---|---|---|
| Setup and assessment | Claude Code (Opus 5.5) | Portable setup for Windows and macOS (`SETUP.md`, `stage-demo.sh`, `.gitattributes`), an assessment of what is implemented and what is not (`HANDOVER.md`), a real run of every suite on Windows (`TEST_REPORT.md`) | Read the assessment; the tests it ran are repeatable by anyone |
| Maqam tonic fix | Claude Code (Opus 5.5) | Found that real songs were all called "unsure" because the fit bar was set on near-perfect synthetic vocals; the bar now follows the looseness of the notes; the tonic can be named by hand (contract 1.3); before/after measurements (`packages/maqam/results/tonic-*.md`), 18 new maqam tests | Listen. The AI cannot hear the result, and it was not measured on separated vocals |
| ElevenLabs preparation | Claude Code (Opus 5.5) | Voice-design, trial and account scripts with dry runs and credit gates, a fake server that checks the key never leaks, a runbook, a provenance field on every performance | Create the account and key, approve each spend, design the voices, run the first real conversion. **None of that has happened; no credit was spent and the real service was never contacted** |
| Stage fixes | Claude Code (Opus 5.5) | Honest audio-source labels, a Git Bash path bug that silently hid the demo pack, a song-list overflow on narrow screens; a journey driven in Chromium with a scripted browser | Test in Safari, Firefox and on an iPhone |
| Provenance label in the website, final validation, documents, slide plan, this page, the pull request text | Claude Code (Sonnet 5.5) | `describeOrigin` prefers `provenance.label` and never claims ElevenLabs unless it says so; refreshed `STATUS.md`, `HANDOVER.md`, `README.md`, `TEST_REPORT.md`, `PRESENTATION.md`, `PR_PHASE7.md` | Review; fill in team names and the contribution table |

### What the AI did not do

- It did not listen to any audio: the separated vocals, the local voice, the retuned excerpts and the
  lip sync are unjudged by ear.
- It did not run Demucs (not installed on this machine, for lack of disk), a real ElevenLabs conversion,
  a real microphone test, or any test in Safari, Firefox or on a phone.
- It did not commit, push, merge or deploy; the coordinator commits.

### Honest limits of the AI's work

- The AI wrote tests for its own code. They show the code does what the AI intended, not that the music is good.
- Its measurements use synthetic vocals and software-shifted audio; the documents say so wherever it matters.
- Where a document and the code disagreed, this phase corrected the document (for example the test counts in
  `STATUS.md`) and left the code alone unless a test showed a fault.
