# AnySpeed Recognition API — contract v1

The web app and the API are built against this document. If one side needs a
change, change this file first.

- Local base URL: `http://localhost:8000`
- The web app never calls the API host directly from the browser. It calls its
  own origin at `/engine/*`, which Next.js rewrites to the API
  (`/engine/v1/identify` → `{API_URL}/v1/identify`). No CORS, no API URL in
  client code.
- All responses are JSON. Errors are `{"error": {"code": "...", "message": "..."}}`
  with a 4xx/5xx status.

## Shared types

```ts
type EngineName = "classic" | "peaknet";

interface Track {
  id: string;            // FMA track id, zero-padded, e.g. "067474"
  title: string;
  artist: string;
  album: string | null;
  genre: string | null;
  duration_s: number;    // length of the indexed clip (≈30)
  license: { name: string; url: string | null };
  fma_url: string | null;   // attribution link to the track page
  audio_url: string | null; // preview audio (CORS-enabled); null if unavailable
}

interface Candidate { track_id: string; title: string; artist: string; score: number }

interface EngineResult {
  engine: EngineName;
  matched: boolean;          // score cleared the engine's threshold
  track: Track | null;       // best candidate, present whenever any candidate exists
  score: number;             // classic: aligned hash count · peaknet: mean cosine similarity (0..1)
  threshold: number;         // same unit as score; computed per clip - see "How found / not found is decided"
  confidence: number;        // 0..1, comparable across engines, for UI meters
  speed: number | null;      // estimated playback speed (1.35 = 35% faster). classic: always null; peaknet: null for clips shorter than 5 s
  pitch_st: number | null;   // estimated pitch offset in semitones against the library recording (+2 = two semitones higher). classic: always null; peaknet: null for clips shorter than 5 s, or when the API has no pitch profiles (see "Pitch estimate")
  offset_s: number | null;   // where in the song the clip starts
  latency_ms: number;
  candidates: Candidate[];   // top 5, best first
  pitch_search: PitchSearch | null; // peaknet only, see "Pitch search". null for classic, for a silent clip, and when the search is not calibrated
  debug: ClassicDebug | PeakNetDebug | null; // present when ?debug=1
}

interface PitchSearch {
  tried_st: number[];        // the pitch shifts (semitones) that were undone and tried, in order; [0] = only the plain PeakNetFP pass
  chosen_st: number;         // the one this result comes from; 0 = the plain pass. May be fractional (the refined pass)
  plain: { track_id: string | null; score: number; matched: boolean }; // what the plain pass alone gave (PeakNetFP as published)
}

interface ClassicDebug {
  n_peaks: number;
  n_hashes: number;          // hashes generated from the clip
  n_hash_hits: number;       // hashes found anywhere in the database
  peaks: [number, number][];           // [t_s, f_hz] constellation, ≤ 800 points
  matches: [number, number][];         // [t_query_s, t_song_s] for the best candidate, ≤ 500
  histogram: { bin_s: number; offsets_s: number[]; counts: number[] }; // offset histogram of best candidate
}

interface PeakNetDebug {
  n_segments: number;        // 1 s segments, 0.5 s hop
  n_peaks: number;           // peaks per segment fed to the network (256)
  peaks: [number, number, number][];   // [t_s, f_hz, amplitude 0..1], ≤ 800 points
  matches: [number, number, number][]; // [t_query_s, t_song_s, similarity], one per (segment, retrieved hit) of best candidate
  line: { slope: number; intercept_s: number } | null; // fitted t_song = slope * t_query + intercept
}

interface IdentifyResponse {
  id: string;                // "run_..." unique id
  created_at: string;        // ISO-8601 UTC
  clip: { duration_s: number; sample_rate: number; rms_db: number; source: "mic" | "file" | "speedlab" };
  truth: { track_id: string; speed: number; pitch_st: number } | null; // echoed when the caller knows the answer (Speed Lab); pitch_st is 0 when not sent
  engines: { classic: EngineResult; peaknet: EngineResult };
  agreement: "both_same" | "peaknet_only" | "classic_only" | "disagree" | "none";
  timing_ms: { decode: number; classic: number; peaknet: number; total: number };
}
```

## Endpoints

### `GET /health`
```json
{ "status": "ok", "version": "1.0.0",
  "engines": {
    "classic": { "ready": true, "tracks": 500, "hashes": 3750000 },
    "peaknet": { "ready": true, "tracks": 500, "segments": 29500, "index": "IVFPQ", "params": 169000, "pitch": true, "pitch_search": true } } }
```

### `GET /v1/tracks`
Query: `q` (search title/artist, optional), `genre` (optional), `limit` (default 50, max 500), `offset` (default 0).
```json
{ "total": 500, "genres": ["Electronic", "Rock"], "items": [ /* Track */ ] }
```

### `GET /v1/tracks/{id}` → `Track` (404 if unknown)

### `POST /v1/identify`
Body: a WAV file, sent raw with `Content-Type: audio/wav`.
**Preferred format: mono, 16-bit PCM, 8000 Hz** (the browser resamples before
upload; 10 s ≈ 160 KB). Any sample rate / channel count is accepted and
converted server-side. Length 1–30 s (longer is trimmed to the first 30 s,
shorter than 1 s → 422 `clip_too_short`). Max body 4 MB (413 `clip_too_large`).

Query parameters:
| name | values | meaning |
|---|---|---|
| `source` | `mic` \| `file` \| `speedlab` | where the clip came from (default `file`) |
| `debug` | `0` \| `1` | include the `debug` blocks (default `1`) |
| `engines` | `classic,peaknet` | subset to run (default both; omitted engines still appear with `matched:false`, `latency_ms:0`) |
| `true_track_id` | track id | Speed Lab: the known answer |
| `true_speed` | float | Speed Lab: the known speed |
| `true_pitch_st` | float, -12..12 | Speed Lab: the known pitch shift in semitones (default 0) |
| `client_id` | opaque string | anonymous per-browser id, for history |

Returns `IdentifyResponse`. The API never stores the audio — only the result.

#### How found / not found is decided

`matched` is `score >= threshold`, and `threshold` is not a constant:

- **Classic** — an aligned-hash count that depends on the clip's length (a longer clip has
  more hashes and therefore more chance alignments).
- **PeakNetFP** — `min(T, max(F, runner_up + M))`, where `runner_up` is the score of the
  second-best track: a clip is found when it is clearly similar in absolute terms (`T`), or
  clearly ahead of every other track (`M`) and above a floor (`F`). `T`, `M` and `F` also
  depend on the clip's length.

The values are calibrated offline at 2, 3, 5, 6 and 10 s so that about 1 % of songs that are
*not* in the library would be reported as found, and interpolated in between
(`pipeline/evaluate.py`; the table is in `GET /v1/eval` → `engines.*.threshold_by_length`).

#### Pitch estimate

The PeakNetFP network itself only gives the playback speed (the slope of the matching line). The
pitch offset is a separate, second step in the API, on top of that line (`anyspeed/pitch.py`):

1. The query's average spectrum on a log-frequency axis (150 Hz–3 kHz, ¼-semitone bins, whitened) is
   compared with the same profile of the matched track, averaged over the stretch of the song the
   line says the clip covers (`intercept_s … intercept_s + slope · duration`).
2. The lag (±8 semitones) with the highest normalised cross-correlation is the pitch offset,
   refined to a fraction of a bin.

The reference profiles are precomputed by `pipeline/build_pitch_profiles.py` into
`data/pitch_profiles.npz`. Without that file, or for a clip with no fitted line (shorter than 5 s),
`pitch_st` is `null`. Classic never reports a pitch (its `(f1, f2, Δt)` hashes carry no tuning
information to read it from). `GET /health` → `engines.peaknet.pitch` says whether the profiles are loaded.

#### Pitch search

PeakNetFP was trained on time-stretched audio only. A clip whose pitch was shifted by more than
about one semitone is usually not found by the network alone. The pitch search is AnySpeed's own
addition around the unchanged network (`anyspeed/pitch_search.py`); it is not part of the paper.

A pitch shift of `k` semitones at unchanged tempo is the same as resampling by `2^(k/12)` plus a
time-stretch. So resampling the clip the other way restores the pitch and leaves only a tempo
change of `2^(k/12)` (0.71× to 1.41× for ±6 semitones), which the network is built to survive.

1. The plain pass runs first, exactly as before. If it finds a song clearly, with a score at
   least `clear_lead` (0.05) above its threshold, that is the answer (`tried_st: [0]`): ordinary
   clips cost nothing extra and get the same result as without the search. A song found by less
   than that is the typical wrong answer for a pitch-shifted clip and rare for an ordinary one
   (`GET /v1/eval` → `engines.peaknet.pitch_search.searched_rate`), so those clips are searched too.
2. For clips of at least `min_seconds` (3 s), the clip is then resampled to undo a shift of
   −2, +2, −4, +4, −6 and +6 semitones, and each version goes through the same network and search.
   Any shift within ±7 semitones is at most one semitone away from one of these.
3. One refined pass follows. The pitch estimate above reads what is left of the shift against the
   best candidate so far, and the clip is resampled once more to undo exactly that. It is skipped
   when the remainder is below 0.2 or above 1.5 semitones. (For clips shorter than 5 s the estimate
   uses the fitted line that is too short to be reported as a speed.)
4. Of these passes, the one furthest above its own length-dependent threshold is kept. It must
   also clear a search margin `S`: it replaces the plain result only when its lead minus `S` is
   larger than the plain pass's lead, and it counts as found only when its score reaches its
   threshold plus `S`. `S` depends on the clip length and is calibrated in `pipeline/evaluate.py`
   so that the extra passes report about a further 0.2 % of songs that are not in the library as
   found (per clip length, all speeds pooled; `GET /v1/eval` →
   `engines.peaknet.pitch_search.extra_unknown_song_accept_rate` has the measured value per cell).
5. If nothing is found the result is the pass that came closest, with `matched: false`.

For a result with `chosen_st ≠ 0`:

- `score`, `candidates` and `offset_s` are those of the chosen pass; `threshold` includes `S`.
- `speed` is the true playback speed (the fitted slope times the resampling factor, `2^(chosen_st/12)`).
- `pitch_st` is `chosen_st` plus the residual read by the pitch estimate above on the resampled clip.
- `debug.matches`, `debug.line` and `debug.peaks` are given on the uploaded clip's own time and
  frequency axes, so `line.slope` equals `speed`.
- `latency_ms` covers every pass that was run.

The Classic engine is left as published: it has no pitch search (`pitch_search: null`).
`GET /health` → `engines.peaknet.pitch_search` says whether the search is calibrated and on.

Limits: shifts beyond ±7 semitones are not covered. The tempo left after undoing the shift must
stay inside the network's range, so extreme speed and opposite extreme pitch together (2× with −6,
0.5× with +6) are out of reach.

`speed`, `pitch_st` and `offset_s` describe the best candidate (`track`), whether or not it cleared
the threshold. When `matched` is `false` that candidate is usually the wrong song, so the numbers
measure nothing: a client must not present them as findings. The web app shows them only for a match.

### `GET /v1/history`
Query: `client_id` (optional — filter to one browser), `limit` (default 50, max 200).
```json
{ "persistent": true, "items": [ {
    "id": "run_...", "created_at": "...", "source": "speedlab", "duration_s": 10,
    "truth": { "track_id": "067474", "speed": 1.35, "pitch_st": 2 },
    "classic": { "matched": false, "track_id": null, "title": null, "artist": null, "score": 3, "speed": null, "pitch_st": null, "latency_ms": 11 },
    "peaknet": { "matched": true, "track_id": "067474", "title": "…", "artist": "…", "score": 0.84, "speed": 1.36, "pitch_st": 1.9, "latency_ms": 92 } } ] }
```
`persistent:false` with an empty list means no server-side store is configured;
the web app then shows only the browser's own history (localStorage).

### `GET /v1/eval`
The offline evaluation, generated by `pipeline/evaluate.py`. 404 `eval_unavailable` until it has been run.

All matrices have one row per clip length and one value per speed
(`matrix[length_index][speed_index]`); a value is `null` when it does not apply.

```json
{ "generated_at": "…",
  "dataset": { "name": "PeakNetFP time-stretched test set (Zenodo 10.5281/zenodo.15646861)",
               "tracks": 500, "queries_per_cell": 2000, "stretch_tool": "SoX tempo",
               "stretched_audio": "…where the stretched audio came from…",
               "database": "500 library tracks (no distractor tracks)" },
  "speeds": [0.5,0.6,0.7,0.8,0.9,0.95,0.975,1.0,1.05,1.1,1.2,1.4,1.6,1.8,2.0],
  "lengths_s": [2,3,5,6,10],
  "engines": {
    "classic": { "hit_rate": [[…]], "found_rate": [[…]], "false_accept_rate": [[…]], "unknown_song_accept_rate": [[…]],
                 "threshold": 16, "threshold_by_length": [12, 12, 14, 14, 16], "queries": [[…]] },
    "peaknet": { "hit_rate": [[…]], "found_rate": [[…]], "false_accept_rate": [[…]], "unknown_song_accept_rate": [[…]],
                 "threshold": 0.54, "threshold_by_length": [0.69, 0.65, 0.61, 0.60, 0.54],
                 "margin_by_length": [0.12, 0.11, 0.10, 0.09, 0.09], "floor_by_length": [0.58, 0.52, 0.47, 0.45, 0.41],
                 "queries": [[…]], "speed_mae": [[…]], "speed_within_5pct": [[…]],
                 "pitch_search": { "hypotheses_st": [-2, 2, -4, 4, -6, 6], "min_seconds": 3, "clear_lead": 0.05,
                                   "target_false_positive_rate": 0.002, "margin_by_length": [null, 0.05, 0.05, 0.05, 0.05],
                                   "searched_rate": [[…]], "plain_found_rate": [[…]], "plain_false_accept_rate": [[…]],
                                   "plain_unknown_song_accept_rate": [[…]], "extra_unknown_song_accept_rate": [[…]],
                                   "unknown_queries": [[…]] } } },
  "thresholds": { "by_length": [ { "seconds": 2, "classic": 12, "peaknet": 0.69, "peaknet_margin": 0.12, "peaknet_floor": 0.58, "search_margin": 0.05 } ],
                  "pitch_search": { "hypotheses_st": [-2, 2, -4, 4, -6, 6], "min_seconds": 3, "clear_lead": 0.05, "margin": 0.05,
                                    "target_false_positive_rate": 0.002, "method": "…" } },
  "paper": { "reference": "…", "note": "…", "claims": [ { "text": "…", "source": "Sec. 4.2" } ] } }
```

Two accuracy measures, both 0..1:

- **`found_rate`** — the right track came first **and** its score cleared the engine's
  decision threshold. This is what the app actually reports to a user ("found"), so it is
  the headline number on the dashboard.
- **`hit_rate`** — top-1 hit rate, the paper's metric: the right track came first, whatever
  the score. With only 500 tracks in the database a handful of chance hash matches is
  enough to rank first, so this number is generous to the Classic engine; show it as the
  secondary view ("paper's metric"), with that caveat in the caption.
- `false_accept_rate` — a wrong track was reported as found.
- `unknown_song_accept_rate` — the same queries with their own track removed from the
  database, i.e. songs that are *not* in the library: how often something was reported as
  found anyway. Calibrated to about 1 % per rule.
- `threshold` is the value at the longest clip length; `threshold_by_length` (and, for
  PeakNetFP, `margin_by_length` / `floor_by_length`) follow `lengths_s`.
- `engines.peaknet.pitch_search` — present when the pitch search was calibrated in this run.
  PeakNetFP's `found_rate`, `false_accept_rate` and `unknown_song_accept_rate` then include the
  search, because they describe what the app reports; `hit_rate` stays the plain network's top-1
  rate, the paper's metric. Inside it:
  - `margin_by_length` — the search margin `S` per clip length (`null` where clips are too short to
    be searched); `clear_lead`, `min_seconds`, `hypotheses_st` as the API uses them.
  - `searched_rate` — share of these (speed-only) queries the search ran for.
  - `plain_found_rate`, `plain_false_accept_rate`, `plain_unknown_song_accept_rate` — the three
    rates without the search: the plain network and its decision rule.
  - `extra_unknown_song_accept_rate` — songs not in the library that only the search reports as
    found, measured on `unknown_queries` queries per cell (that side of the search always runs, so
    it is evaluated on part of the queries). `unknown_song_accept_rate` is the plain rate plus this.
- `speed_mae` — mean absolute error of PeakNetFP's speed estimate (in ×), over correct
  answers. `speed_within_5pct` — share of those within 5 % of the true speed. Both are
  `null` for clips shorter than 5 s: the engine does not report a speed for those
  (`EngineResult.speed` is `null`).

### `GET /v1/stats` — numbers for the landing page
```json
{ "tracks": 500, "hours_indexed": 4.2, "segments": 29500, "hashes": 3750000,
  "model_params": 169000, "embedding_dim": 128, "runs_total": 1234 }
```
`runs_total` is `null` when no run-history store is configured.
