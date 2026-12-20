# AnySpeed — presentation pack

Everything the team needs for the 7–10 minute slot and the professor's three
questions.

| | |
|---|---|
| App | <https://anyspeed.vercel.app> |
| AI build log | <https://anyspeed-ai-logs.vercel.app> |
| API reference | <https://anyspeed-api.vercel.app/docs> |
| Full results | [`RESULTS.md`](RESULTS.md) |
| Slide plan and notes | [below](#slide-deck-updated-20-december-2026-phase-7) |
| System design | [`SYSTEM_DESIGN.md`](SYSTEM_DESIGN.md) |

---

## Question 1 — How many services are in the project?

**Seven.** Four run in the cloud, three run on the developer's machine or as a repository.

| # | Service | What it does | Technology | Where |
|---|---|---|---|---|
| 1 | **Web app** | Everything the user touches: Identify, Speed Lab, Evaluation, Library, History, About. Also does the audio work in the browser (recording, 8 kHz conversion, time-stretching) | Next.js, TypeScript | Vercel |
| 2 | **Recognition API** | Runs both engines on a clip and returns the two answers with the data for the plots | Python, FastAPI, NumPy, Faiss | Vercel |
| 3 | **Audio storage** | The 500 song previews | Vercel Blob | Vercel |
| 4 | **Offline pipeline** | Builds the song library and both indexes, runs the evaluation, proves our model equals the authors' | Python, SoX, TensorFlow (test only) | Laptop |
| 5 | **AI log collector** | After every AI turn, saves what was sent and what came back, with private details removed | Node.js + Claude Code hook | Laptop |
| 6 | **AI log store** | The saved logs, kept apart from the code | Separate GitHub repository | GitHub |
| 7 | **AI log website** | Shows the prompts, the responses, how many agents were used and which were active | Next.js (static) | Vercel |

If asked "where are the two engines?" — they are the two halves of service 2
(`classic.py` and `peaknet/`). They share one process so a request needs one
upload and one network hop.

If asked "is there a database?" — recognition needs none: the indexes
(13 MB) ship with the API. A shared history store (Redis) is supported but
optional and not switched on yet; history is kept per browser.

## Question 2 — What is completed, and what remains?

See [`STATUS.md`](STATUS.md) for the full list. Short version:

**Completed**

- Both engines, tested (54 automated tests) and running in production.
- PeakNetFP runs the authors' own trained weights; our NumPy port is verified against their TensorFlow code.
- All six features from our slides: Identify, side-by-side result, speed detection, Speed Lab, evaluation dashboard, library & history.
- Library of 500 Free Music Archive songs — the same tracks the paper is tested on.
- Evaluation the paper's way, on the paper's own stretched test files: 15 speeds × 5 clip lengths × 2,000 queries, both engines.
- Three deployments (app, API, AI log site) plus audio storage.
- Automatic AI logging with a separate repository and website.

**Remaining**

- Try it with real microphones on real phones (so far only simulated).
- Switch on the shared history store.
- A pitch-robust model. Pitch-shifted clips are now found by our own pitch search around the unchanged network (measured on all 500 tracks, see the headline numbers below), but the network itself was still trained on time-stretch only.

## Question 3 — Who did what?

The work splits into five workstreams. **Write each member's name in the Owner
column** — one owner per row; with a smaller team, combine rows.

| Workstream | Owner | What they built | What to show | Files to know |
|---|---|---|---|---|
| A. Research & Classic engine | ________ | Read both papers; the Shazam-style engine: peaks → hashes → offset histogram | The Classic card and its three plots; why the diagonal breaks at 1.35× | `services/api/anyspeed/classic.py`, `dsp.py` |
| B. PeakNetFP engine | ________ | The model's front end and network in NumPy, the authors' weights, the parity test, search and speed estimate | The PeakNetFP card, the tilted line, "slope = speed"; the parity numbers | `services/api/anyspeed/peaknet/`, `pipeline/parity_test.py` |
| C. Web app | ________ | All pages; in-browser recording, resampling and time-stretching | Identify and Speed Lab live | `apps/web/src/` |
| D. Data & evaluation | ________ | The 500-song library, both indexes, the evaluation and threshold calibration | The Evaluation page; the results tables | `pipeline/`, `docs/RESULTS.md` |
| E. Deployment & AI logs | ________ | API service, the three deployments, the automatic AI log and its website | The architecture diagram; the AI log site | `services/api/app/main.py`, `ai-logs/` |

Every member should be able to say, in one sentence each: what their part
receives, what it produces, and one thing that went wrong and how it was fixed
(the "Risks" table at the end of [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) has real examples).

---

## Demo script (about 9 minutes)

| Time | Who | What happens | Say |
|---|---|---|---|
| 0:00 | — | Home page on screen | "Shazam can't recognise a song that is sped up. A 2025 paper can. We built both and put them side by side." |
| 0:45 | A | About page → "Two papers, two roles" | Classic: pairs of peaks hashed as (f1, f2, Δt). PeakNetFP: the same peaks, a small neural network. |
| 1:45 | C | **Speed Lab**: pick a song, leave the dial at 1×, press Identify | "At normal speed both engines find it." Point at the two diagonals. |
| 2:45 | C + B | Turn the dial to **1.35×**, play a second of it, Identify | "Classic: not found. PeakNetFP: found — and it reads the speed, 1.35×." Show the tilted line: *the slope is the speed.* |
| 4:00 | C | Press **Run the sweep** (15 speeds, 0.5×–2×) | Watch Classic drop out beyond about ±10 % while PeakNetFP stays. |
| 5:00 | D | **Evaluation** page | The same experiment over 2,000 queries per cell. State the headline numbers below, then the caveat: 500 songs, no distractors. |
| 6:00 | C | **Identify** with the microphone (or upload a file if the room is noisy) | "Recorded in the browser, converted to 8 kHz there; the server never stores the audio." |
| 6:45 | E | Architecture diagram (`SYSTEM_DESIGN.md` §3) | Seven services. The API is small because the browser does the audio work and TensorFlow is only used offline. |
| 7:45 | E | **AI log site** | Every prompt and response, captured automatically; the agent timeline shows which agents ran and when. |
| 8:30 | all | Done / remaining, contributions | One sentence each. |

### Headline numbers to quote

<!-- headline:start (generated by pipeline/make_results_md.py) -->

All from [`RESULTS.md`](RESULTS.md) — 2,000 queries per cell, 10-second clips unless stated.

| | ● Classic | ▲ PeakNetFP |
|---|---:|---:|
| Identified at 1× | 100.0 % | 100.0 % |
| Identified at 1.1× | 99.9 % | 100.0 % |
| Identified at 1.2× | 59.6 % | 100.0 % |
| Identified at 1.4× | 13.5 % | 100.0 % |
| Identified at 2× | 9.9 % | 100.0 % |
| Identified at 0.5× | 4.0 % | 100.0 % |
| Worst case over all 15 speeds, 2-second clips | 1.3 % | 90.0 % |

- **Classic works within about ±10 % of the original speed** (99.6 % at 0.9×, 99.9 % at 1.1×) and collapses beyond it.
- **PeakNetFP is identified in 99.9 % or more of clips of 5 s and longer at every speed from 0.5× to 2×**; its top-1 hit rate (the paper's metric) never drops below 99.6 % in any cell.
- **Speed read-out:** within 5 % of the true speed for 96.7–100 % of 10-second clips; mean error 0.004–0.024×.
- **Unknown songs:** a song that is not in the library is reported as found 0.9–2.2 % of the time by PeakNetFP and 0.4–1.5 % by Classic (calibration target: 1 % per rule).
- **Test audio:** the paper's published files (SoX tempo).
- **Is it the authors' model?** On 3,540 one-second segments of real music our port's fingerprints match the authors' TensorFlow code with mean cosine similarity 0.999999; 99.97 % of segments above 0.999.
- **Through a simulated loudspeaker + room + noise** (not in the paper; 150 clips): at 1× Classic 100 % vs PeakNetFP 77 %; at 1.5× Classic 3 % vs PeakNetFP 77 %. Each engine has its strength.
- **Pitch-shifted clips (our own addition, not in the paper; 500 queries per cell):** at ±3 semitones PeakNetFP identifies 66–99 % of 10-second clips across the 7 speeds and ranks the right song first in 94–100 % (the network alone identifies 0–2 %, Classic 0 %); at ±6 semitones PeakNetFP identifies 17–99 % of 10-second clips across the 7 speeds and ranks the right song first in 65–100 % (the network alone identifies 0–1 %, Classic 0 %). The low ends are the corners where speed and pitch add up beyond the network's 0.5×–2× range: inside it (59 of 70 shifted cells) PeakNetFP identifies 97.1 % on average (lowest cell 86.8 %), outside it 67.6 % (lowest cell 16.8 %). A wrong song is reported in 0.17 % of pitch-shifted clips on average (the network alone: 0.69 %).
- **Caveat to say out loud:** our database is the 500 test songs only; the paper hides them among 100,000 others, so its task is harder and our numbers are not directly comparable.
- **Model size:** 169,296 parameters; fingerprint database for 4.17 hours of music: 2.6 MB.

<!-- headline:end -->

### A song that shows the effect cleanly

Open <https://anyspeed.vercel.app/speed-lab?track=000134&speed=1.35> — "Street Music" by AWOL, already set
to 1.35×. Checked on the live site: PeakNetFP names it and reads 1.35×, Classic finds nothing, and the
15-speed sweep ends 15 / 15 for PeakNetFP against 6 / 15 for Classic (only 0.9×–1.1×). About one song in
seven still survives Classic at 1.4×, so use this one rather than a random pick.

### Before you start

1. Open <https://anyspeed.vercel.app> and run one identification a minute before presenting — the first request after a pause is slower.
2. Check the laptop's sound output; the Speed Lab plays audio.
3. Allow the microphone for the site in advance if you plan the microphone demo.
4. Backup if the microphone misbehaves: upload any file from the Library (or stay in the Speed Lab, which needs no microphone).
5. Backup if the network is down: screenshots of each page are worth having on a slide.

## Likely questions

**Why does the Classic engine break?** Its hash contains the time gap between
two peaks, and its score counts hashes that line up on a diagonal of slope 1.
Play the clip 35 % faster and every gap shrinks by 35 % and the diagonal tilts —
both assumptions fail.

**How does PeakNetFP survive?** Each second of audio becomes 256 peaks
(frequency, time, loudness). A PointNet++ network trained on stretched copies
maps that point cloud to a 128-number fingerprint that barely moves when time is
stretched.

**How do you know the speed?** Matches are found second by second. Plot clip
time against song time: at 1× the points fall on a 45° line; at 1.35× the line
is 1.35 times steeper. We fit the line and report its slope.

**Is it really the authors' model?** Yes — their published weights. We rewrote
the forward pass in NumPy so the server does not need TensorFlow, and a test
compares the two on real music (numbers in `RESULTS.md` §5).

**Why not just deploy their TensorFlow code?** TensorFlow is about a gigabyte.
The model itself is 169,296 numbers. NumPy is enough.

**Did you train anything?** No. Out of scope, and unnecessary: the weights are
public.

**Why are your numbers higher than the paper's?** The paper hides the 500 test
songs among 100,000 others. Our database is the 500 songs only. We say so on
the Evaluation page.

**Why does Classic still score well on "top-1" at extreme speeds?** With only
500 songs, a handful of accidental hash matches is enough to rank first. That
is why the headline measure is "identified": ranked first *and* confident.

**What decides "found" vs "not found"?** A threshold calibrated so that about
1 % of songs that are not in the library would be accepted — the method in the
Shazam paper.

**How were the AI logs captured?** A hook runs after every AI turn, reads the
session transcript, removes private details (paths, e-mail, tokens, account
ids) and writes JSON into a separate repository; the log website is built from
that repository.

**How many agents?** The log site's Overview and Agents pages give the live
count, with the exact instructions each agent received and what it returned.

**What would you do next?** Retrain the network with pitch augmentation (our
pitch search works around the published weights; the paper leaves pitch as
future work), real-device microphone tests, a bigger library with distractors.

---

## Slide deck (updated 20 December 2026, Phase 7)

The deck is built from this plan. There is no `.pptx` in the repository and no generator script, so the
slides are made by hand from the table below (the previous version of this page is kept as
`PRESENTATION_backup_2026-12-20.md`). **Rule for every slide: one picture, at most three short lines.** The
detail goes in the speaker notes. Everything marked **OURS** is our work; everything marked **PAPER** is the
authors' (Cortès-Sebastià et al., ISMIR 2025) or Wang's (2003/2006).

| # | Slide | Picture on the slide | Source of the picture |
|---|---|---|---|
| 1 | AnySpeed: song recognition at any speed | The Speed Lab dial at 1.35x | live site |
| 2 | The problem | A spectrogram stretched by 1.35x next to the original | Speed Lab |
| 3 | PAPER: PeakNetFP | The paper's pipeline figure (cite it) | the paper |
| 4 | PAPER: architecture | Peaks -> point cloud -> PointNet++ -> 128 numbers | draw it |
| 5 | PAPER: fingerprinting method | Classic: pair of peaks -> (f1, f2, dt) hash; PeakNetFP: 256 peaks per second | `About` page plots |
| 6 | Dataset | 500 FMA clips, 4.17 hours, licence per track | Library page |
| 7 | Speed and pitch recognition | Tilted match line: slope = speed | Identify result |
| 8 | OURS: what we added | Two columns: PAPER (network, weights) / OURS (everything else) | below |
| 9 | Methodology | 15 speeds x 5 clip lengths x 2,000 queries, the paper's own stretched files | RESULTS.md section 1 |
| 10 | Benchmark: speed | Line chart, identified % against speed, two engines | RESULTS.md section 1 |
| 11 | Benchmark: pitch | Heat map, speed x semitones (OURS pitch search) | RESULTS.md section 7 |
| 12 | Integration: ElevenLabs | One arrow: sung vocal -> voice service -> persona voice. Badge: **READY, NOT RUN** | `/stage` origin badge |
| 13 | **PLACEHOLDER: the first real conversion** | Empty frame, text "RESULT PENDING: no real ElevenLabs conversion has been made" | fill in after the run |
| 14 | Vocal separation | Mix -> Demucs -> vocal + backing. Badge: **NOT RUN ON THIS MACHINE** | `STUDIO.md` |
| 15 | Maqam mathematics: cents | The cents table of the five maqamat | `MAQAM_ENGINE.md` 2.2 |
| 16 | Maqam retuning | Pitch curve before and after, notes snapped to degrees | `evaluate.py` plots |
| 17 | Tonic estimation and its limits | 60 of 68 right on test vocals; 236 of 244 library excerpts still "unsure" | `tonic-after.md` |
| 18 | 3D avatars and lip sync | Four characters; the mouth shapes (visemes) | `/stage` |
| 19 | System architecture | Box diagram below | below |
| 20 | Limitations | Five icons, one line each | below |
| 21 | Future work | A short list | below |
| 22 | Live demo workflow | Numbered strip, with the offline branch | below |
| 23 | How we used AI | Timeline of agents | [`AI_USAGE.md`](AI_USAGE.md), log site |

### What goes on slide 8: paper against ours

| PAPER (not ours) | OURS |
|---|---|
| Classic peak-pair hashing (Wang) | The side-by-side app, Speed Lab, evaluation dashboard, library, history |
| The PeakNetFP network and its trained weights | The NumPy port of the forward pass (verified against the authors' TensorFlow code) and the Faiss song search with speed read-out from a fitted line |
| The 500-song test set and stretched files | The calibrated found / not-found rule; the speed x pitch benchmark; the pitch search around the unchanged network |
| | The persona Studio: Demucs cut, maqam engine, local voice, mouth shapes, four generated characters, the Stage |
| | ElevenLabs integration with credit gates and provenance labels |

### Speaker notes

**1. Title.** One sentence: Shazam cannot recognise a song played at 1.35x; a 2025 paper can; we built both and
put them side by side, and then built a stage where invented performers sing a song in a maqam.

**2. The problem.** Speeding a song up shrinks every time gap and moves every pitch. Classic hashes contain
the time gap between two peaks, so they stop matching. Show the diagonal tilting.

**3-5. The paper (PAPER).** Name the paper and authors on the slide. Classic: peaks, pairs, hash
(f1, f2, dt), vote for a common time offset. PeakNetFP: each second becomes 256 peaks (frequency, time,
loudness); a PointNet++ network (169,296 parameters) maps the point cloud to a 128-number fingerprint that
barely moves under time stretch. We did not train anything; we use the authors' published weights.

**6. Dataset.** The paper's own test set: 500 Free Music Archive clips, 4.17 hours, each with its licence.
The paper hides these among 100,000 distractors; we do not, so our top-1 numbers are not comparable with
theirs. Say it before anyone asks.

**7. Speed and pitch.** Matches are found second by second; plotting clip time against song time gives a
line whose slope is the speed. Pitch: the paper leaves it as future work and the network saw time-stretch
only. OURS: the pitch search undoes a trial shift and asks the network again.

**8. Ours against paper.** Walk the table. The pitch search is never presented as part of the paper, and
Classic has no pitch search.

**9. Methodology.** 15 speeds (0.5x to 2x) x 5 clip lengths (2, 3, 5, 6, 10 s) x 2,000 queries per cell, both
engines, 300,000 answers, on the paper's published files (checksum verified). "Identified" means ranked first
and confident; the threshold is calibrated so about 1 % of unknown songs would be accepted.

**10. Benchmark (numbers from `RESULTS.md`, 10 s clips).** Identified at 1.2x: Classic 59.6 %, PeakNetFP 100 %.
At 1.4x: 13.5 % against 100 %. At 2x: 9.9 % against 100 %. At 0.5x: 4.0 % against 100 %. Hardest case (2 s
clips, worst speed): 1.3 % against 90.0 %. Classic works inside about +-10 % of the original speed. Unknown
songs are reported as found 0.9-2.2 % of the time by PeakNetFP.

**11. Pitch (OURS).** 500 queries per cell, software-shifted copies of the library. Inside the network's
0.5x-2x range 97.1 % identified on average; outside it 67.6 %; worst cell 16.8 % (2x with -6 semitones).
Say it was not measured through a microphone.

**12. ElevenLabs integration.** Status, said plainly: the code is complete and tested against a fake server;
the account, the restricted key and the designed voices are the owner's to make; every credit-spending step
asks first (dry run, cost shown, typed yes). Planned run about 350 credits of the Free plan's 10,000. **No
real conversion has been made.** Every performance the audience hears today is local DSP and the badge says
"Local DSP", never ElevenLabs. The label comes from the Studio's provenance field and a test server's output
is labelled MOCK.

**13. PLACEHOLDER.** Leave this slide as it is until the owner runs `studio.trial` with the real key. Then
replace the frame with the real result: the label `ElevenLabs (live)`, credits charged, and a short audio
clip. If the run does not happen before the talk, delete the slide or keep it with the pending text; do not
fill it with a local voice sample.

**14. Vocal separation.** Demucs splits a song into vocal and backing so only the vocal is retuned and
re-voiced. The worker and its integration exist and are tested with a stand-in; the three tests with the
real model are skipped because the separation environment (810 MB plus 86 MB of weights) was not installed on
this machine for lack of disk. Without it the whole mix is treated as the vocal and every performance
carries a warning.

**15. Cents.** cents = 1200 x log2(f2/f1); an octave is 1200, a semitone 100, a quarter tone 50. Table of the
engine's degrees: Nahawand 0 200 300 500 700 800 1100; Hijaz 0 100 400 500 700 800 1000; Rast 0 200 350 500
700 900 1050; Bayati 0 150 300 500 700 800 1000; Saba 0 150 300 400 700 800 1000. These are nominal values;
real performance departs from them, and each row is only one form of its maqam.

**16. Retuning.** Find the pitch curve, group it into notes, find the tonic, give each note a degree and an
octave, move it to the target maqam's degree, keep vibrato around the new centre, rebuild the voice with the
WORLD vocoder with the spectral envelope untouched so the timbre stays. Measured on synthetic vocals with
known notes: 100 % of note centres within 15 cents of the target degree for all five maqamat (116 results).
It changes interval sizes only: not phrases, not modulations.

**17. Tonic and its limits.** On 68 synthetic vocals the tonic was right on 60 (within 25 cents); all eight
misses are one melody that ends on its fifth, and the engine said "unsure" on all eight. On real songs it
used to say "unsure" on 240 of 244 excerpts because the fit bar had been set on near-perfect vocals; after the
fix it is 236 of 244. That is still mostly unsure, and the truthful answer on whole mixes: the tonic agrees
between two halves of a song only half the time. It has not been measured on separated vocals (no Demucs
here). A wrong tonic breaks everything, so the user can name the tonic by hand. Nobody has judged the result
by ear: a listener who knows the maqamat is needed ([`LISTENING_EVAL.md`](LISTENING_EVAL.md)).

**18. Avatars and lip sync.** Four invented performers (Rashed, Layan, Zayn, Nova), generated by Blender
scripts, no downloaded asset, no real person's likeness. Mouth shapes are classified from the vocal's sound
(NumPy only) and played in time with the audio. Lip sync has not been judged against sound by a person.

**19. Architecture.**

```text
 browser (Next.js, Vercel) --- /identify ---> Recognition API (FastAPI, NumPy + Faiss, Vercel)
        |                                         Classic + PeakNetFP + pitch search, 500-song index
        | /stage (laptop only)
        v
 Studio (FastAPI, 127.0.0.1:8100, never deployed)
   cut -> licence check -> separate (Demucs, optional) -> voice (ElevenLabs | local DSP | mock)
       -> maqam retune -> mix -> mouth shapes -> performance.json (+ provenance label)
        |
        +-- credit ledger and cap, cache, demo pack for the public site
```

**20. Limitations.** No distractor songs; pitch search weak at extreme speed plus pitch; no real
ElevenLabs result yet; Demucs not run here and tonic unsure on mixes; nobody has listened; microphone only
tested with synthetic sources; Safari, Firefox and iPhone not tested on real devices.

**21. Future work.** Retrain the network with pitch augmentation; a bigger library with distractors; the first
real ElevenLabs run and designed voices; Demucs on a machine with disk; a listening study with maqam
listeners; Seed-VC as a second voice converter; real-device tests.

**22. Live demo workflow.**
1. Before: `bash scripts/stage-demo.sh` (add `--live` only if the owner approves spending), open `/stage`, play one performance to warm up.
2. Speed Lab at 1.35x: Classic fails, PeakNetFP finds it and reads the speed.
3. Stage: pick a song and persona, choose a maqam, Generate, then switch to the original and back.
4. Show the origin badge: it says what the voice really is.
5. **Offline fallback:** with the Studio stopped or the network off, the Stage still plays the prepared pack and says the Studio is not running; a new request is sung by the local voice with a notice. If the site itself is down, use the screenshots on the slides.

**23. How we used AI.** Claude Code agents wrote and reviewed code and documents; every prompt and response
is captured automatically in a separate repository and website. This phase's work is listed in
[`AI_USAGE.md`](AI_USAGE.md). Say what the AI did not do: it did not listen to any audio, did not spend any
ElevenLabs credit, and did not run Demucs.
