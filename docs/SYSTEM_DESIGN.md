# AnySpeed — system design

Song recognition that keeps working when the song is played faster or slower
(0.5×–2×). The system runs two published methods on the same clip and shows
them side by side.

- [1. Goals and scope](#1-goals-and-scope)
- [2. From the papers to the design](#2-from-the-papers-to-the-design)
- [3. Architecture](#3-architecture)
- [4. Services](#4-services)
- [5. How one recognition request flows](#5-how-one-recognition-request-flows)
- [6. The engines](#6-the-engines)
- [7. Data](#7-data)
- [8. API](#8-api)
- [9. Web app](#9-web-app)
- [10. AI build logs](#10-ai-build-logs)
- [11. Evaluation](#11-evaluation)
- [12. Deployment](#12-deployment)
- [13. Performance, reliability, security, privacy](#13-performance-reliability-security-privacy)
- [14. Licences](#14-licences)
- [15. Decisions and alternatives](#15-decisions-and-alternatives)
- [16. Limits and next steps](#16-limits-and-next-steps)

---

## 1. Goals and scope

| In scope | Out of scope |
|---|---|
| Identify a song from a short clip (microphone or file) | Pitch shifts beyond ±7 semitones; a pitch-robust Classic engine (it stays the baseline as published) |
| Playback speeds from 0.5× to 2× | Songs outside our library |
| Pitch shifts from −6 to +6 semitones, by a search around the unchanged network (§6.3, our own addition) | Retraining the network for pitch |
| Two engines side by side: Classic vs. PeakNetFP | Live performances and covers |
| A library of Free Music Archive songs | Training a new model |
| Evaluation done the paper's way | App-store release |
| Web app for phone and laptop | |

Functional requirements, straight from the team's slides: **Identify**,
**side-by-side result**, **speed detection**, **Speed Lab**, **evaluation
dashboard**, **library & history**. Course requirements: every prompt sent to
the AI and every response is logged, stored separately from the code, and shown
on a separate website together with the agents that were used.

## 2. From the papers to the design

| Idea | Source | Where it lives |
|---|---|---|
| Spectral peaks (constellation map) | Wang 2003/2006, Sec. 2.1 | Peak picking in both engines (`anyspeed/dsp.py`, `classic.py`, `peaknet/frontend.py`) |
| `(f1, f2, Δt)` hash, sorted hash table | Wang, Sec. 2.2 | `anyspeed/classic.py` — `hashes_from_peaks`, `ClassicIndex` |
| Offset histogram / diagonal of slope 1 | Wang, Sec. 2.3 | `ClassicIndex.match` |
| Threshold from the false-positive score distribution | Wang, Sec. 2.3.1 | `pipeline/evaluate.py` — `calibrate` |
| 1 s segments, 0.5 s hop, 256-band mel, top-256 peaks | PeakNetFP, Sec. 3 + authors' config | `anyspeed/peaknet/frontend.py` |
| PointNet++ fingerprint, 128-d, 169k weights | PeakNetFP, Sec. 3, Table 1 | `anyspeed/peaknet/model.py` (authors' weights) |
| Faiss IVF-PQ search, song-level sequence score | PeakNetFP, Sec. 3.3 + authors' `eval_faiss.py` | `anyspeed/peaknet/search.py` |
| Speeds 0.5×→2× (15 factors), clips of 2/3/5/6/10 s, top-1 hit rate | PeakNetFP, Sec. 4 | `pipeline/evaluate.py`, Speed Lab, dashboard |
| FMA test tracks | PeakNetFP test set (Zenodo) | The 500-song library |

Why the first paper breaks and the second does not: time-stretching leaves the
frequencies alone and rescales time. Shazam's hash contains a time difference
`Δt`, and its scoring assumes query time and song time advance together (a
diagonal of slope 1). At 1.35× both assumptions fail. PeakNetFP fingerprints
each second of audio with a network trained to be insensitive to stretching,
and the match is then a straight line whose **slope is the playback speed**.

## 3. Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[Web app UI]
    DSP["Audio in the browser<br/>mic capture · decode · 8 kHz resample · time-stretch"]
  end

  subgraph Vercel
    WEB["1 · Web app<br/>Next.js"]
    API["2 · Recognition API<br/>FastAPI"]
    BLOB[("3 · Audio storage<br/>Vercel Blob")]
    LOGSITE["7 · AI log website<br/>Next.js static"]
  end

  subgraph "Inside the API"
    CL["Classic engine ●<br/>peak-pair hashes"]
    PN["PeakNetFP engine ▲<br/>PointNet++ + Faiss"]
    IDX[("Indexes<br/>2.8 M hashes · 29,500 fingerprints")]
  end

  subgraph Offline
    PIPE["4 · Pipeline<br/>library · indexes · evaluation · parity test"]
    COL["5 · AI log collector<br/>Claude Code hook"]
    LOGREPO[("6 · AI log store<br/>separate Git repository")]
  end

  UI --> DSP
  DSP -- "POST /engine/v1/identify<br/>10 s WAV ≈ 160 KB" --> WEB
  WEB -- rewrite --> API
  API --> CL & PN
  CL & PN --> IDX
  UI -- "previews" --> BLOB
  PIPE -- "index files + eval.json" --> API
  PIPE -- "MP3 previews" --> BLOB
  COL --> LOGREPO --> LOGSITE
```

Three ideas shape the layout:

1. **The browser does the audio work.** It records, decodes, resamples to
   8 kHz mono and (in the Speed Lab) time-stretches. The API therefore receives
   a tiny WAV, needs no ffmpeg, and never holds a user's original audio.
2. **The API is small and stateless.** NumPy + Faiss only; both indexes and the
   model weights (13 MB together) ship inside the deployment and are loaded
   into memory once per instance.
3. **Everything heavy is offline.** TensorFlow, SoX and the datasets are used
   only by the pipeline on a developer machine.

## 4. Services

| # | Service | Technology | Runs on | Responsibility | Talks to |
|---|---|---|---|---|---|
| 1 | **Web app** | Next.js (App Router), TypeScript, Tailwind | Vercel | All user-facing features; in-browser audio processing; proxies `/engine/*` to the API | API, audio storage |
| 2 | **Recognition API** | Python, FastAPI, NumPy, Faiss | Vercel Functions | Runs the Classic and PeakNetFP engines; serves library metadata, evaluation results, history | Indexes (in-process), run-history store |
| 3 | **Audio storage** | Vercel Blob (public, CDN) | Vercel | The 500 song previews | — |
| 4 | **Offline pipeline** | Python, SoX, Faiss, TensorFlow (parity test only) | Developer machine | Builds the library and both indexes, runs the evaluation, proves the port matches the authors' model | Zenodo, FMA |
| 5 | **AI log collector** | Node.js script + Claude Code hooks | Developer machine | After every AI turn: reads the session transcript, redacts it, writes the log store | Log store |
| 6 | **AI log store** | Git repository of JSON files | GitHub (separate repo) | The record of every prompt, response, tool call and agent run | — |
| 7 | **AI log website** | Next.js static export | Vercel (separate project) | Shows what was sent to the AI and what came back, and which agents were active | Log store (at build time) |

The two engines are modules of service 2, not separate services: they share one
process so a request pays for one network hop and one audio decode.

Optional eighth piece: a **run-history store** (Redis over REST, Upstash). The
API uses it when its credentials are present; without it, history lives in each
browser's local storage.

## 5. How one recognition request flows

```mermaid
sequenceDiagram
  participant U as User
  participant B as Browser
  participant W as Web app (Vercel)
  participant A as Recognition API
  U->>B: taps "Identify" (mic) / drops a file / Speed Lab
  B->>B: capture or decode → mono → 8 kHz → 16-bit WAV
  B->>W: POST /engine/v1/identify (audio/wav)
  W->>A: rewrite to /v1/identify
  A->>A: decode, check length (1–30 s) and level
  par Classic ●
    A->>A: STFT → peaks → hashes → lookup → offset histogram
  and PeakNetFP ▲
    A->>A: mel → peaks → PointNet++ → Faiss top-20 → line fit (slope = speed)
  end
  A-->>B: both results + debug data (peaks, match points, fitted line)
  B->>U: two cards side by side, detected speed, match plot
  A--)A: append result summary to history (no audio)
```

## 6. The engines

Both engines work on 8 kHz mono audio and share one STFT (1024-point Hann
window, hop 256 → 31.25 frames per second, 7.8 Hz per bin).

### 6.1 Classic ● — Shazam-style hashing

`services/api/anyspeed/classic.py`

1. **Constellation.** A time–frequency cell is a peak if it is the maximum of
   its neighbourhood (±3 frames, ±10 bins) and within 70 dB of the clip's
   loudest cell. A density rule keeps the 24 strongest peaks per second.
2. **Hashing.** Each peak is an anchor; it is paired with up to 8 later peaks
   inside a target zone (up to 63 frames ≈ 2 s ahead, ±160 bins). A pair
   becomes a 24-bit hash `[f1 : f2 : Δt]` (9 + 9 + 6 bits). The index stores
   32-bit hash + 32-bit `[track : anchor frame]`, sorted by hash — the 64-bit
   record layout described in the paper.
3. **Search.** Query hashes are located by binary search. For each track the
   offsets `t_song − t_query` are histogrammed; the score is the tallest bin
   (together with its right neighbour, because the query is not aligned to the
   database's frame grid).
4. **Decision.** "Found" means the score clears a threshold calibrated from the
   scores the engine gives to songs that are *not* in the library (Sec. 11). The
   threshold grows with clip length, because a longer clip has more hashes and
   therefore more chance alignments.

Nothing compensates for speed, on purpose: this engine is the baseline whose
failure the project demonstrates.

### 6.2 PeakNetFP ▲ — learned fingerprint on peaks

`services/api/anyspeed/peaknet/`

| Stage | What happens | File |
|---|---|---|
| Segments | 1 s windows every 0.5 s | `frontend.py` |
| Mel-spectrogram | 256 mel bands, 300–4000 Hz, 32 frames; dB relative to the segment's maximum, 80 dB range mapped to [0, 1] | `frontend.py` |
| Peaks | cells equal to the max of their 3×3 neighbourhood; the 256 strongest, ordered by amplitude; each is a point `(freq, time, amplitude)` | `frontend.py` |
| Network | PointNet++: two multi-scale set-abstraction layers (200 → 100 anchors, three radii each) and a global layer → 128-d unit vector. 169,296 weights, no biases, no batch-norm | `model.py` |
| Retrieval | Faiss IVF-PQ (256 lists, 64-byte codes, nprobe 40), 20 neighbours per query segment | `search.py` |
| Song-level match | for the 8 best candidate tracks: similarity matrix (query segments × song segments), then the straight line with the highest mean similarity | `search.py` |
| Speed | the slope of that line; refined by a weighted least-squares fit with sub-segment interpolation. Reported for clips of 5 s or more | `search.py` |
| Decision | found if the score is high in absolute terms, **or** clearly ahead of the runner-up track and above a floor: `score ≥ min(T, max(F, runner_up + M))`, with `T`, `M`, `F` calibrated per clip length | `service.py` (`DecisionTable`) |

**The weights are the authors'.** `pipeline/convert_weights.py` reads their
published TensorFlow checkpoint (21 tensors) into a 0.7 MB `.npz`.

**The code is a NumPy port, proven against the original.**
`pipeline/parity_test.py` runs the authors' TensorFlow implementation and our
port on the same audio and compares every stage. On 60 library songs
(3,540 one-second segments): peak clouds identical in 99.6 % of segments;
fingerprints agree with mean cosine similarity 0.999999, 99.97 % of segments
above 0.999, worst segment 0.9965. The residual differences are float rounding
between different FFT/BLAS libraries. Report: `docs/parity_report.json`.

**Two deliberate additions to the authors' search code.**

1. They estimate the stretch factor from pairwise ratios of matched segment
   ids; we scan slopes and offsets over the exact similarity matrix (a small
   Hough transform) and then refine. Same idea — sequence matching along a
   stretched diagonal — but it also yields a usable speed read-out.
2. The paper's system always returns a match and leaves "is this song in the
   database at all?" as future work. A product has to say "not found", so we
   add the decision rule above. The lead-over-runner-up part exists for
   microphone audio: a room and a small loudspeaker lower every similarity, but
   the right track still stands clear of the others.

### 6.3 Pitch search — our addition around PeakNetFP

`services/api/anyspeed/pitch_search.py`, `service.py` (`Recognizer.peaknet_search`)

The published network was trained on time-stretched audio only, and the paper
leaves pitch as future work: a clip shifted by more than about a semitone is
usually not found. We did not retrain anything. The search only decides which
versions of the clip the unchanged network sees.

| Step | What happens |
|---|---|
| Idea | A pitch shift of `k` semitones at the same tempo equals resampling by `2^(k/12)` plus a time-stretch. Resampling the clip the other way restores the pitch and leaves a tempo change of `2^(k/12)` (0.71×–1.41× for ±6 semitones), which is what the network was trained for |
| Plain pass | Always first. If it finds a song clearly (score at least 0.05 above its threshold) that is the answer: an ordinary clip costs nothing extra and gets the same result as before |
| Hypotheses | Otherwise, for clips of 3 s and more: undo −2, +2, −4, +4, −6, +6 semitones and run each version through the same network and search. Any shift within ±7 semitones is at most one semitone from one of them |
| Refined pass | The pitch estimate (`pitch.py`) reads what is left of the shift against the best candidate so far; the clip is resampled once more to undo exactly that |
| Decision | The pass furthest above its own threshold is kept. A pass other than the plain one must also clear a search margin, calibrated per clip length on songs that are not in the library (§11) |
| Read-outs | Speed = fitted slope × resampling factor. Pitch = the shift that was undone + the residual from the pitch estimate. The debug plots are mapped back to the uploaded clip's axes |

Why a narrow plain result is searched too: a song found only just above its
threshold is the typical wrong answer for a pitch-shifted clip, and it is rare
for an ordinary one, so the extra passes are spent where they matter.

The response says how a result was reached (`pitch_search.tried_st`,
`chosen_st`, and what the plain pass alone gave), and the result card states
when a song was found by the search. The Classic engine has no such step: it
is the baseline, kept as published.

Limits: the tempo left after undoing the shift must stay in the network's
range, so extreme speed with the opposite extreme pitch (2× with −6 st, 0.5×
with +6 st) is the weak corner; shifts beyond ±7 semitones are not covered;
a searched clip costs up to eight passes instead of one (§13).

## 7. Data

| Item | Content | Size | Where |
|---|---|---|---|
| Library audio | 500 FMA clips, 30 s each (4.17 h), the paper's test tracks | 240 MB WAV (8 kHz) | `data/library/` (not in Git) |
| Track metadata | title, artist, album, genre, licence, FMA link | 0.25 MB | `services/api/data/tracks.json` |
| Classic index | 2,828,598 hash records | 7.4 MB | `classic_index.npz` |
| PeakNetFP database | 29,500 fingerprints × 128 (float16) | 2.6 MB | `peaknet_db.npz` |
| Faiss index | IVF-PQ over the same vectors | 2.4 MB | `peaknet.faiss` |
| Model weights | 169,296 float32 | 0.7 MB | `peaknet_weights.npz` |
| Evaluation | hit rates by speed × length, thresholds | small JSON | `eval.json` |
| Previews | MP3 per track | on Vercel Blob | `AUDIO_BASE_URL` |
| Run history | one compact JSON summary per recognition, no audio | Redis list (optional) | Upstash |
| AI logs | prompts, responses, tool calls, agent runs | JSON per session | separate repository |

The library is exactly the 500 tracks PeakNetFP is tested on, so the model has
never seen them in training and the evaluation can follow the paper.

## 8. API

Full contract: [`API_CONTRACT.md`](API_CONTRACT.md).

| Endpoint | Purpose |
|---|---|
| `POST /v1/identify` | Run both engines on a WAV clip |
| `GET /v1/tracks`, `GET /v1/tracks/{id}` | Library, with search and genre filter |
| `GET /v1/eval` | Offline evaluation results |
| `GET /v1/history` | Past recognitions (when a store is configured) |
| `GET /v1/stats`, `GET /health` | Numbers for the home page; readiness |

- Input limits: 1–30 s, body ≤ 4 MB; any WAV sample rate/bit depth is
  converted server-side with a windowed-sinc resampler.
- Errors are always `{"error": {"code", "message"}}`.
- Rate limit: 90 identify calls per minute per client address, per instance.
- Each request is written to the platform log as one structured JSON line
  (what was asked, what each engine answered, timings).

## 9. Web app

`apps/web` — Next.js, TypeScript, Tailwind.

| Page | What it does |
|---|---|
| Home | The idea in one screen, live numbers from `/v1/stats` |
| Identify | Record ~10 s or upload a file → two result cards (● vs ▲), detected speed, constellation and match plots |
| Speed Lab | Pick a library song, set a speed 0.5×–2× and a pitch shift −6 to +6 semitones (free, or linked to the speed like a record), listen, identify; sweep the paper's 15 speeds |
| Evaluation | Accuracy by speed and clip length for both engines, speed-estimate error, what the paper reports |
| Library | All 500 songs: search, genre filter, preview, licence and attribution |
| History | Past searches (this browser, plus the shared store when configured) |
| About | The two papers, the paper→code table, scope, citations |

In-browser audio pipeline: `getUserMedia` with echo cancellation, noise
suppression and auto-gain **off** (they damage music) → raw PCM capture →
mono → resample to 8 kHz → 16-bit WAV → upload. Time-stretching for the Speed
Lab is rendered offline in the browser so the same buffer is played and sent.

Design: neo-brutalist, inspired by the Positivus reference (see
[`DESIGN_BRIEF.md`](DESIGN_BRIEF.md)); the two engines keep the colours and
glyphs of the team's slides everywhere.

## 10. AI build logs

```mermaid
flowchart LR
  CC["Claude Code session<br/>(lead + sub-agents)"] -- "Stop / SubagentStop hook" --> COL["collector/export.mjs"]
  COL -- "redact + structure" --> DATA[("data/<br/>index.json + sessions/*.json")]
  DATA -- "git push" --> REPO[("separate repository")]
  REPO -- "build" --> SITE["AI log website"]
```

- **Capture is automatic.** A Claude Code hook runs the collector after every
  turn; nobody copies and pastes prompts.
- **What is recorded:** each prompt sent to the AI, each response, every tool
  call (name, summarised input, truncated result), and every sub-agent run with
  the prompt it was given, its report, and its start/end time.
- **Stored separately:** its own Git repository and its own deployment.
- **Redaction before anything is written:** home paths, e-mail addresses,
  tokens and keys, account ids; a leak self-check scans the output.
- **The site** shows headline counts, the conversation as "sent → received",
  an agents page, and a timeline of which agents were active when.

## 11. Evaluation

`pipeline/evaluate.py` follows Sec. 4 of the PeakNetFP paper:

- database: the 500 test clips; queries: the paper's own published stretched
  copies of those clips (SoX `tempo`, 15 factors from 0.5 to 2); clip lengths
  2, 3, 5, 6, 10 s;
- 2,000 queries per (speed, length) cell — 4 random excerpts per track;
- both engines answer every query.

Two measures are reported:

- **Top-1 hit rate** — the paper's metric: the right track ranked first.
- **Identified** — the right track ranked first *and* cleared the decision
  threshold. This is what a user of the app experiences.

Thresholds are calibrated as Wang describes (Sec. 2.3.1): every query is asked
a second time with its own track removed from the database — that is how the
engine scores a song that is *not* in the library — and the threshold is set
where only about 1 % of those unknown songs would be reported as found. This is
done separately for each clip length, with all speeds pooled.

The pitch search (§6.3) is calibrated in the same run. For part of the queries
(2 of the 4 excerpts per track and speed) the search is also run with the
query's own track removed; the margin a searched result must clear is set, per
clip length, where the search reports a further 0.2 % of those unknown songs as
found. The dashboard's "identified", "false accepts" and unknown-song figures
describe the app with the search; the top-1 hit rate stays the plain network's.

`pipeline/eval_speed_pitch.py` goes beyond the paper: every speed × every pitch
shift, both engines on the same queries. Each query is time-stretched (SoX
`tempo`) and pitch-shifted (librosa) at the preview's full sample rate and only
then reduced to 8 kHz, as the browser does. It reports, per cell, the top-1 and
found rates, wrong songs reported as found, the same for the plain network
without the search, and the speed and pitch errors. Its output,
`apps/web/public/data/evaluation_matrix.json`, feeds the "Speed × pitch" section
of the Evaluation page.

`pipeline/robustness_check.py` also goes beyond the paper, which tests
time-stretching only: it repeats the test through a simulated
loudspeaker-room-microphone path (band-limiting, echo, noise), because the
app's Identify page listens through a microphone.

Differences from the paper, which make our absolute numbers easier:
no 100,000-track distractor database; excerpts start at random positions
instead of on the segment grid.

Results are generated into `services/api/data/eval.json` and shown on the
dashboard; every table is in [`RESULTS.md`](RESULTS.md).

## 12. Deployment

| Piece | Live at | Vercel project | Root directory | Trigger |
|---|---|---|---|---|
| Web app | <https://anyspeed.vercel.app> | `anyspeed` | `apps/web` | push to `main` |
| Recognition API | <https://anyspeed-api.vercel.app> (`/docs` for the interactive reference) | `anyspeed-api` (Frankfurt) | `services/api` | push to `main` |
| AI log website | <https://anyspeed-ai-logs.vercel.app> | `anyspeed-ai-logs` | `site` (logs repo) | push to the logs repo |
| Audio previews | Blob store `anyspeed-previews` | — | — | `pipeline/node/upload_previews.mjs` |

Source: `github.com/BO3LE/anyspeed` (code) and `github.com/BO3LE/anyspeed-ai-logs` (logs), both private.

Configuration:

| Variable | Service | Meaning |
|---|---|---|
| `API_URL` | web | Base URL of the API, target of the `/engine/*` rewrite |
| `NEXT_PUBLIC_LOGS_URL` | web | Link to the AI log site |
| `AUDIO_BASE_URL` | api | Public base URL of the previews |
| `CORS_ORIGINS` | api | Allowed origins (default `*`; the API is read-only apart from identify) |
| `KV_REST_API_URL`, `KV_REST_API_TOKEN` | api | Optional run-history store |
| `NEXT_PUBLIC_APP_URL` | logs site | Link back to the app |

Python 3.12 and NumPy 1.26.4 are pinned so the production API computes
bit-identical fingerprints to the offline pipeline that built the index.

## 13. Performance, reliability, security, privacy

**Latency (10 s clip, one CPU core):** on a laptop, Classic ≈ 15 ms and
PeakNetFP ≈ 80–140 ms (19 segments × ~4 ms of network, plus search); on the
deployed function, ≈ 30 ms and ≈ 400 ms. The PointNet++ forward pass is ~89 M
multiply-adds per segment and dominates. BLAS threading is pinned to one thread
because it slows these small matrix products down.

A clip the pitch search runs for costs up to eight PeakNetFP passes instead of
one; the measured times are in [`RESULTS.md`](RESULTS.md) §7. Ordinary clips are
answered by the plain pass alone.

**Cold start:** the API loads 13 MB of index data on its first request; later
requests on the same instance reuse it.

**Scaling the library.** Storage grows linearly: ≈ 15 KB of hashes and ≈ 5 KB
of fingerprints per 30 s track. Classic lookup is `O(log N)` per hash;
PeakNetFP retrieval is already IVF-PQ, the index type the paper uses for
100,000 tracks. Beyond a few thousand tracks the indexes should move out of the
deployment bundle into object storage and be memory-mapped.

**Reliability.** No database is on the request path; if the optional history
store is down, recognition still answers. The web app shows an honest error
state when the API is unreachable.

**Security.** No secrets in the browser; the API URL stays server-side behind
the rewrite. Input is validated and bounded (size, duration, parameters).
Rate limiting per client address. Archives are parsed with fixed output names
(no path taken from an archive).

**Privacy.** Audio is processed in memory and discarded; only a result summary
(track, scores, timings) is logged. The AI logs are redacted before they are
written.

## 14. Licences

| Material | Licence | Consequence |
|---|---|---|
| PeakNetFP code (authors) | CC BY-NC-SA 4.0 | Our port in `anyspeed/peaknet/` is shared under the same licence, with attribution; non-commercial use only |
| PeakNetFP checkpoint | MIT | Converted weights are redistributed with attribution |
| PeakNetFP test set | CC BY-SA 4.0 | Used for the library and evaluation, with attribution |
| FMA tracks | Creative Commons, per track | Each track shows its licence and a link to its FMA page |
| Everything else in this repo | MIT | — |

## 15. Decisions and alternatives

| Decision | Alternative | Why |
|---|---|---|
| Run the authors' weights through a NumPy port | Ship TensorFlow in a container | TensorFlow is ~1 GB installed; the port needs only NumPy, starts in a second on serverless, and is verified against the original |
| Faiss IVF-PQ plus exact re-scoring | Brute-force only | Follows the paper; exact re-scoring of 8 candidates keeps accuracy |
| Slope search over the similarity matrix | Authors' pairwise-ratio estimate | More robust, and gives the speed read-out the product needs |
| Audio processing in the browser | Upload originals, decode server-side | Small uploads, no ffmpeg, better privacy, works on serverless |
| Library = the paper's 500 test clips | A custom FMA subset | Tracks unseen in training; evaluation mirrors the paper |
| Indexes inside the deployment | Database / object storage | 13 MB total; zero external dependencies on the request path |
| History optional (Redis over REST) | Postgres | No driver needed; the app works without it |
| AI logs in a separate repo + static site | Database-backed log service | "Stored separately" is literal; no backend to fail during the presentation |

## 16. Limits and next steps

- Pitch-shifted audio is found through the pitch search (§6.3), which is our
  own step around the unchanged network, not a pitch-robust model. Its results
  on the full library are in [`RESULTS.md`](RESULTS.md) §7. It covers −7 to +7
  semitones, is weakest where extreme speed meets the opposite extreme pitch,
  and was measured on software-shifted copies of the library's own recordings,
  not through a microphone. The Classic engine is not robust to pitch at all.
  Retraining the network with pitch augmentation is the real fix and is not
  done.
- The published weights were trained with time-stretch augmentation only (no
  noise or room simulation). In our simulated microphone test PeakNetFP still
  ranks the right song first most of the time, but with lower scores, so it
  says "not found" more often than on clean audio; at normal speed the Classic
  engine is the more robust of the two. Figures are in `RESULTS.md`. Real
  microphone recordings have not been measured.
- A song outside the library is reported as found about 1 % of the time (by
  design of the calibration); clips shorter than 5 s are less reliable.
- 500 tracks, no distractors: accuracy numbers are easier than the paper's.
- The speed estimate needs ≥ 5 s of audio.

## 17. The Stage and the Studio (personas and maqam)

Added after the recognition system, and separate from it: nothing here runs in the recognition API.
The plan is [`PERSONA_ROADMAP.md`](PERSONA_ROADMAP.md); the shared types and endpoints are
[`STUDIO_CONTRACT.md`](STUDIO_CONTRACT.md); each part has its own document
([`STUDIO.md`](STUDIO.md), [`AVATARS.md`](AVATARS.md), [`MAQAM_ENGINE.md`](MAQAM_ENGINE.md)).

```
 presenter's laptop only                              public website (static)
 ┌──────────────────────────────────────────┐         ┌─────────────────────────────────┐
 │ Studio  127.0.0.1:8100                   │  pack   │ /stage                          │
 │ cut → separate → voice → maqam → mix     │ ──────▶ │ reads a performance index:      │
 │        → mouth shapes                    │ (files) │   the demo pack, else the       │
 │ voice: ElevenLabs (only if switched on   │         │   samples shipped with the site │
 │        and confirmed) | cache | local    │ ◀─────  │ Studio panel only when the      │
 │ ledger: monthly cap, reserve             │  HTTP   │ build names a loopback address  │
 └──────────────────────────────────────────┘ (laptop)└─────────────────────────────────┘
```

- **A performance is a folder**: `performance.json` (who sings, which song and licence, maqam,
  origin, provider, credits, notices), the audio, the mouth-shape track and the expression track.
  The Stage plays any index of such folders, so the same page serves the shipped samples, a demo
  pack and what the Studio has just made.
- **The public site never needs the Studio.** `NEXT_PUBLIC_STUDIO_URL` is accepted only for
  `http://127.0.0.1`, `localhost` or `[::1]`; unset, the panel is not rendered and no request leaves
  for it. `NEXT_PUBLIC_STAGE_INDEX_URL` names a pack; if it cannot be read the page says so and
  falls back to the shipped samples.
- **Credit safety.** ElevenLabs is called only when the Studio was started with live conversion on
  *and* the request asks for it; the website asks for it only after showing the estimate and
  getting a confirmation. An identical request is served from the cache. The ledger enforces a
  monthly cap and keeps a reserve for the demonstration. Any failure of the service ends in the
  local voice with a notice, never in an error page.
- **Honest labels.** Every performance shows its origin: `live` and `cached` are ElevenLabs
  conversions and carry "Voice conversion: elevenlabs.io"; `local` is our signal processing and
  `mock` a synthesiser, and both say that they are not a voice conversion.
- **Licences.** The Studio refuses a song whose licence forbids changes or could not be verified,
  and each performance carries the song's licence and link.
- **Loading.** three.js and the models are loaded by `/stage` alone (the navigation link to it is
  not prefetched). The persona on stage loads first; the other three follow and are drawn once off
  screen, so a switch shows the new character in about 30 ms.
- **Sound in Safari and on iPhones.** One `<audio>` element, never remounted; a new file is set and
  played inside the same click or tap; `navigator.audioSession.type` is set to `playback` where it
  exists. The mouth follows `audio.currentTime` from a precomputed track: no Web Audio node touches
  the sound.
- **Not verified:** a real ElevenLabs conversion, listening tests, Firefox, Safari itself and a
  real iPhone ([`STATUS.md`](STATUS.md)).
