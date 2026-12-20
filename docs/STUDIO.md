# The Studio service (Phase 3)

The Studio is the local service that turns a short vocal excerpt into a persona's performance:
audio, lip-sync cues, expression cues, pitch and a manifest. It runs on the presenter's laptop
only, binds to `127.0.0.1`, and is never deployed. It implements `docs/STUDIO_CONTRACT.md`
(version 1.2) sections 4 to 6; the reasons behind the design are in `docs/PERSONA_ROADMAP.md`
sections 3.1 and 5.

**State on 20 December 2026:**

- the service runs and makes a performance end to end with its mock and local voices;
- it follows contract 1.1, which accepted all six changes this document had asked for (section 9);
- **vocal separation is real**: Demucs runs in its own environment and was measured on this
  machine (section 5);
- the ElevenLabs provider is written and tested against a fake server, but it has **never
  contacted ElevenLabs**. There is no account and no key, and nothing here can spend a credit as
  shipped.

Two companion documents sit next to the code:

- [`services/studio/ELEVENLABS_SETUP.md`](../services/studio/ELEVENLABS_SETUP.md): the account,
  the key, the voices, the first live call, the ledger and changing a key, step by step;
- [`services/studio/SEED_VC.md`](../services/studio/SEED_VC.md): what was found about running
  Seed-VC on Apple Silicon, and the decision it leaves.

### What changed since 19 December, for the other phases

1. **A busy or rate-limited ElevenLabs (HTTP 429) is now `provider_unavailable`**, not
   `budget_exceeded`. `budget_exceeded` means credits and nothing else.
2. **Library songs are separated into stems by default** when the separation environment is
   installed (`STUDIO_SEPARATOR=auto`). When it is not, a song is passed through whole, as
   before, and the performance says so in a warning. Recordings and the built-in test tones are
   treated as clean vocals and are not separated.
3. **Nothing is sent to ElevenLabs for audio that is not a vocal worth converting**: a song that
   could not be separated, an excerpt with almost no singing, or an almost silent recording.
   With `provider: "auto"` the local voice is used and a warning says why; with
   `provider: "elevenlabs"` the request fails with `provider_unavailable`.

Also new: a job and a performance may carry `warnings` (left out when there are none), and
`GET /v1/credits` reports `ledger.presentation`.

## 1. Run it

```bash
cd services/studio
/Applications/anaconda3/envs/anyspeed/bin/python -m venv .venv      # its own virtualenv; never install into the conda env
.venv/bin/pip install -r requirements-dev.txt -e ../../packages/contracts
.venv/bin/python -m pytest          # 306 tests pass and 3 are skipped; no network
.venv/bin/python -m studio          # http://127.0.0.1:8100
```

No `.env` file is needed: with none, live conversion is off and the service uses its local
providers. The virtualenv measures 103 MB.

Real vocal separation is optional and lives in a second environment (section 5):

```bash
/Applications/anaconda3/envs/anyspeed/bin/python -m venv .venv-separation
.venv-separation/bin/pip install -r requirements-separation.txt
.venv-separation/bin/python separation/worker.py fetch --models-dir models      # the htdemucs weights, once
```

On this machine that is 810 MB for the environment and 86 MB for the weights. The running
Studio picks it up without a restart.

A mock performance, start to finish (run on 19 December against the service started as above;
repeated on 20 December with the same fields and the same audio size):

```bash
curl -s -X POST http://127.0.0.1:8100/v1/performances -H 'Content-Type: application/json' \
  -d '{"persona_id":"layan","source":{"kind":"sample"},"provider":"mock","duration_s":6}'
# {"id":"7aa6f4753456401cb09ec9b7435607ef","status":"running","stage":null,"performance":null,"error":null}

curl -s http://127.0.0.1:8100/v1/performances/7aa6f4753456401cb09ec9b7435607ef
# {"id":"7aa6…","status":"done","stage":null,"performance":{"schema":"anyspeed.performance/1", … ,
#  "audio_url":"audio.wav","audio_mime":"audio/wav","duration_s":6.0,"visemes_url":"visemes.json",
#  "expression_url":"expression.json","pitch_url":"pitch.json","origin":"mock","provider":"mock",
#  "credits_estimated":0,"credits_charged":0,"attribution":null,"created_at":"2026-12-19T20:35:32Z"},"error":null}

curl -s -o audio.wav http://127.0.0.1:8100/v1/performances/7aa6f4753456401cb09ec9b7435607ef/files/audio.wav
# HTTP 200, audio/wav, 529244 bytes: 44100 Hz, 1 channel, 6.0 s
```

`performance.json`, `visemes.json`, `expression.json` and `pitch.json` are fetched the same way.
The built-in source `{"kind":"sample"}` is a synthetic test tone the Studio generates itself
(`studio-scale`, a minor scale; `studio-phrase` is the other one), so the service can be tried
with no audio files at all.

The same request without `"provider":"mock"` and with `"allow_live":true` shows a warning at
work. Live conversion is off, so the local voice sings and the job says why:

```
"warnings":["ElevenLabs was not used (live_disabled): Live conversion is switched off for this run
(STUDIO_ELEVENLABS_LIVE is not 1). The local-dsp voice was used instead."]
```

## 2. Configuration

Every setting is an environment variable; the same names can go in `services/studio/.env`
(git-ignored; template in `services/studio/.env.example`). The environment wins over the file.
**The API key is the exception: it is read from the `.env` file only.** A key exported in the
shell is ignored, and the key never appears in a log line, an error message or a `repr`.

| Variable | Default | Meaning |
|---|---|---|
| `STUDIO_ELEVENLABS_LIVE` | `0` | `1` switches live conversion on for this run. A request must still say `allow_live: true`. |
| `STUDIO_ELEVENLABS_BASE_URL` | empty | Where the provider sends its calls. Empty: it cannot call anything. The real value is `https://api.elevenlabs.io`. |
| `ELEVENLABS_API_KEY` | empty | `.env` only. A restricted key from the team's Free account. |
| `STUDIO_MONTH_CAP` | `8500` | Credits the ledger lets the Studio spend in one billing period. |
| `STUDIO_LIVE_RESERVE` | `1800` | Credits inside the cap that only presentation mode may use. |
| `STUDIO_PRESENTATION` | `0` | `1` lets live calls draw on the reserve. A server switch, for the presentation only; no request can set it. |
| `STUDIO_CREDITS_PER_MINUTE` | `1200` | Rate used for estimates until a real call has measured the cost. |
| `STUDIO_ELEVENLABS_TIMEOUT_S` | `120` | Time limit of one call to the provider. |
| `STUDIO_PORT` | `8100` | Port on `127.0.0.1`. The host is fixed. |
| `STUDIO_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Browser origins that may use the Studio. |
| `STUDIO_DATA_DIR` | `services/studio/var` | Cache, stems, ledger, uploads, performances. Git-ignored. |
| `STUDIO_PERSONAS_DIR` | `personas` | The persona folders. |
| `STUDIO_TRACKS_JSON` | `services/api/data/tracks.json` | The library's track list, read only. |
| `STUDIO_LIBRARY_AUDIO_DIR` | `data/library/previews` | Folder holding the library audio, named as in each track's `audio_file`. |
| `STUDIO_OUTPUT_FORMAT` | `wav` | `wav` or `mp3` for the final audio. |
| `STUDIO_MAX_UPLOAD_MB` | `50` | Largest upload. |
| `STUDIO_EXTRA_ALLOWED_LICENSES` | empty | Licence URL prefixes the team has cleared by hand, comma-separated (section 6). |
| `STUDIO_SEPARATOR` | `auto` | `auto` or `demucs`: separate songs with Demucs when it is installed. `pass-through`: never separate. |
| `STUDIO_SEPARATION_PYTHON` | `services/studio/.venv-separation/bin/python` | The interpreter of the separation environment. |
| `STUDIO_MODELS_DIR` | `services/studio/models` | Where the Demucs weights were fetched to. Git-ignored. |
| `STUDIO_SEPARATION_MODEL` | `htdemucs` | The Demucs model. Only this one has been fetched and tried. |
| `STUDIO_SEPARATION_THREADS` | `4` | CPU threads the separation may use (the contract's limit of four cores per phase). |
| `STUDIO_SEPARATION_DEVICE` | `cpu` | `mps` uses the Apple GPU. |
| `STUDIO_SEPARATION_TIMEOUT_S` | `600` | After this long a separation is stopped and counts as failed. |
| `STUDIO_SEPARATE_RECORDINGS` | `0` | `1`: uploads are full songs and are separated too. |
| `STUDIO_MIN_VOCAL_SHARE` | `0.01` | A song with a smaller part of its energy in the vocal stem is never sent for paid conversion. |

Where the defaults come from:

- **8,500 and 1,800** follow the budget plan in roadmap section 5.5: 10,000 credits a month, less
  about 600 for voice design (done on the ElevenLabs site, outside the Studio) and about 900
  unallocated, with about 1,800 kept as the live reserve.
- **1,200 credits per minute** is the higher of the two documented Voice Changer prices (roadmap
  section 3.1: 1,000 per minute on the pricing page, about 1,200 on the API pricing page). It is
  a planning figure. The ledger records what each call really cost.
- **50 MB** and the five-minute ceiling for `allow_long` are the documented input limits of the
  Voice Changer (roadmap section 3.1).
- **1 %** for the vocal share sits in a gap that was measured, not chosen by ear (section 5).

`STUDIO_LIBRARY_AUDIO_DIR` has to be set by whoever runs the Studio: this worktree holds no
library audio, so a library track that passes the licence check answers `not_found` until the
variable points at the folder with the preview files.

## 3. Personas and `voice.json`

A persona is a folder: `personas/<id>/persona.json` (owned by the coordinator), the Studio's
`personas/<id>/voice.json`, and Phase 4's `avatar.json`, which `GET /v1/personas` passes through
untouched. **The folders are the registry.** They are read on every request, so adding or
editing one needs no restart and no code change, and since contract 1.1 the id of a persona is
any lower-case slug (2 to 32 of `a-z`, `0-9` and `-`, starting with a letter) that is also the
name of its folder. The four that ship are simply the first four.

Two commands look after the folders:

```bash
.venv/bin/python -m studio personas            # every folder: what is ready, what is still to do
.venv/bin/python -m studio personas --json     # the same as JSON
.venv/bin/python -m studio personas new maya --name Maya --style "acoustic folk" --voice-brief "soft, breathy female"
```

- `personas` lists each persona with what it has (`voice.json`, a local voice, an ElevenLabs
  voice, an avatar), what one voice-design attempt would cost, and what is still to do. It exits
  with status 1 if any folder had to be skipped, so it can serve as a check. Today it reports
  the same two open items for all four: no ElevenLabs voice yet, and no `avatar.json` (the
  avatars are on Phase 4's branch).
- `personas new` writes `persona.json` and a `voice.json` template for a new character and
  refuses an id that is not a slug, a folder that exists and empty fields (status 2). Options:
  `--order`, `--formant-ratio`, `--tilt`, `--language`. The new persona can sing at once with
  the local and mock voices. What stays manual: tuning its local timbre, writing its voice-design
  prompt and preview text, an ElevenLabs voice if a slot is free, and the avatar. The command
  reminds whoever runs it that a persona is an original, fictional character.

A folder whose name is not a slug or whose `persona.json` does not validate is left out (the
reason is logged at start-up and shown by `personas`) instead of stopping the service; a persona
whose `voice.json` is missing or invalid is still listed, with that reason against every
provider except `mock`.

```json
{
  "schema": "anyspeed.persona.voice/1",
  "persona_id": "rashed",
  "providers": {
    "elevenlabs": {
      "voice_id": null,
      "model_id": "eleven_voice_changer_v2",
      "voice_changer_mode": "singing",
      "pitch_shift_semitones": 0,
      "remove_background_noise": false,
      "voice_design": {
        "status": "not designed",
        "brief": "deep, warm male",
        "prompt": "A man in his late forties with a deep, warm baritone. …",
        "preview_text": "…",
        "preview_language": "ar",
        "notes": "An original, fictional voice. Do not base it on, name, or steer it towards any real singer or speaker. …"
      }
    },
    "local-dsp": { "pitch_semitones": 0, "formant_ratio": 0.88, "tilt_db_per_octave": -1.5 },
    "seed-vc":   { "reference_audio": null },
    "mock":      { "tremolo_hz": 4.0 }
  }
}
```

- One entry per provider. A provider with no entry is reported as not ready for that persona.
- **`elevenlabs.voice_id` is `null` for all four personas.** While it is `null` the persona
  cannot be converted live, whatever the switches say. After the team designs a voice on the
  ElevenLabs site, they paste its id here and set `voice_design.status`.
- `model_id` is always sent. The API reference says that without it the deprecated
  `eleven_english_sts_v2` is used, which is not the singing model.
- `voice_design` is the written brief for the person who designs the voice: `prompt` is the text
  for the voice-design form, `preview_text` a short line in the persona's language. Measured
  lengths: prompts of 288, 314, 267 and 246 characters (Rashed, Layan, Zayn, Nova) and preview
  texts of **exactly 100 characters each**. ElevenLabs documents 100 as the shortest preview
  text it takes and charges a design attempt by that text's characters, so an attempt costs 100
  credits, which is what the roadmap's budget (section 5.5) counts. The texts carry no
  diacritics, because how those are counted is not documented. `personas` and a test check the
  lengths, so a later edit that makes a text longer or shorter is reported.
- `local-dsp` holds the free timbre settings: `formant_ratio` moves the vocal-tract colour (below
  1 is darker, above 1 brighter), `tilt_db_per_octave` tilts the spectrum, `pitch_semitones`
  transposes. Current values: Rashed 0.88 / −1.5, Layan 1.10 / 0.5, Zayn 1.04 / 1.5, Nova
  1.07 / −0.5. They were set from the voice briefs and have not been judged by a listener.
- The personas are original fictional characters. Nothing in these files names or describes a
  real person, and the brief says so to whoever designs the voice.

## 4. HTTP API

The paths and shapes are the contract's section 5 and the `Studio*` types in
`apps/web/src/lib/stage/contract.ts`. The error codes are exactly the contract's twelve; a check
at import time fails if the two lists drift apart.

| Code | Status | When |
|---|---|---|
| `bad_request` | 400 | malformed body or field. 415 when a JSON endpoint gets another content type, 411 for an upload with no length, 403 for a non-local `Host` or a foreign `Origin` |
| `not_found` | 404 | unknown job, file, track, upload or path |
| `unknown_persona`, `unknown_maqam` | 404 | |
| `too_long` | 400 | more than 15 s without `allow_long`, or more than 300 s with it |
| `license_forbids_changes` | 403 | a No-Derivatives or unverified library track, or an upload whose stated licence forbids changes |
| `live_disabled` | 403 | `provider: "elevenlabs"` while live is off or `allow_live` is not `true` |
| `budget_exceeded` | 403 | credits: the ledger refuses the cost, or ElevenLabs says the account's credits are used up |
| `provider_unavailable` | 503 | the named provider cannot be used: no voice id, no key, a key that is not accepted or lacks a permission, a plan or account refusal, ElevenLabs busy or down, a network failure, an answer that is not audio, Seed-VC not installed; also when nothing was sent because the excerpt is not a vocal worth converting |
| `copyrighted_material` | 422 | ElevenLabs refused the upload as copyrighted music |
| `upload_too_large` | 413 | |
| `internal_error` | 500 | an unexpected failure |

Behaviour worth knowing:

- **`provider` defaults to `"auto"`**: ElevenLabs if a cached result exists or live conversion is
  permitted, otherwise `local-dsp`. An `auto` request always produces a performance and labels it
  honestly. **Naming a provider is strict**: if it cannot be used the request fails with the code
  above instead of quietly becoming something else.
- **`warnings`** on a job and on its performance say in plain words what was not done as asked:
  live conversion was asked for and the local voice sang instead (with the error code and the
  reason), a song was not separated, an excerpt had almost no singing, the maqam step was a
  stand-in, a drone could not be made. The field is left out when there is nothing to say, so
  anything written for contract 1.0 still reads the same. A warning never carries a path of this
  machine, the API key, or text sent by ElevenLabs.
- Errors known before any work starts are returned by `POST /v1/performances` itself. Errors found
  while the job runs (for example the audio file of an allowed track is missing) come back as a
  job with `status: "failed"` and the same error object.
- `allow_live`, `allow_long` must be real JSON booleans. `"true"` or `1` is refused: consent to
  spend is not guessed from a string.
- `duration_s` defaults to 15 s (or to the end of the source if that comes first).
- Jobs run one at a time in a background thread. A finished performance is a folder
  `var/performances/<id>/` with `performance.json`, the audio and the three JSON tracks; its
  `*_url` fields are file names relative to the manifest, as the contract asks, so the folder can
  be copied into a demo pack as it is. Finished performances are still served after a restart.
- `POST /v1/uploads` takes `file` and `license` (free text, required). The recording is decoded,
  stored as a WAV under `var/uploads/<id>/` and never leaves the machine unless a later request
  with `allow_live` sends its excerpt to ElevenLabs. Formats: whatever libsndfile reads (WAV,
  FLAC, OGG, MP3); `ffmpeg` is used as a fallback decoder only if it happens to be on the `PATH`.
  The uploader states the licence; the Studio cannot check it and refuses only a statement that
  forbids changed versions.
- **Local only, enforced per request.** Besides binding to `127.0.0.1`, the service refuses a
  request whose `Host` is not local (DNS rebinding) or whose `Origin` is not one of
  `STUDIO_CORS_ORIGINS`, and JSON endpoints accept only `application/json`. Without this, any web
  page open in the presenter's browser could ask the Studio to spend credits.

`POST /v1/estimate` takes the contract's optional fields `source`, `start_s`, `seed`,
`allow_live` (default `true`: an estimate answers "what if I agreed?") and `allow_long`. With a
`source`, `cached` is exact, because the cache key depends on the audio; without one it is
always `false`. An estimate never converts and never separates anything: for a song it uses the
stems only if they are already in the cache. If it can already see that nothing would be sent
(point 3 at the top), it answers with the local plan and the reason
`Nothing would be sent to ElevenLabs: …`.

`GET /v1/credits` reports the account when live is on and the ledger always:
`ledger.month_cap`, `ledger.month_spent`, `ledger.live_reserve` and, read-only,
`ledger.presentation`. When the account cannot be read the answer keeps its shape with
`source: "ledger"`, and the reason is written to the Studio's console.

## 5. The pipeline, and what is real

Contract order: cut the excerpt → separate → convert the voice → extract pitch → apply the maqam →
mix → visemes. `GET /health` reports the implementation of each stage. On this machine today:

```json
"stages": {"separate":"demucs htdemucs","voice":"auto: elevenlabs, then local-dsp","pitch":"stand-in",
           "maqam":"stand-in","mix":"numpy-rms","visemes":"stand-in"}
```

`separate` says `pass-through` on a machine where the separation environment or the weights are
missing.

| Stage | Today | Real or stand-in | What replaces it |
|---|---|---|---|
| separate | Demucs `htdemucs` for library songs when installed; pass-through for clean vocals | **real** | |
| voice | `mock`, `local-dsp`, `elevenlabs` (off), `seed-vc` (placeholder) | see section 7 | |
| pitch | autocorrelation tracker in `studio/standins/maqam_standin.py` | stand-in | `maqam.extract_pitch` (Phase 5) |
| maqam | returns the vocal unchanged with a warning | stand-in | `maqam.retune` (Phase 5) |
| mix | vocal over the allowed backing stems, levels by RMS, NumPy; takes an optional drone | real | |
| visemes | mouth open and close from loudness, no vowel shapes | stand-in | `visemes.analyse` (Phase 4) |

- **The stand-ins are replaced automatically.** At start-up the Studio tries
  `import maqam` and `import visemes`. If a package imports and has the contract's functions, it
  is used and `/health` shows its name and version; otherwise the stand-in is. Installing the
  package into the Studio's virtualenv is the whole switch.
- **The maqam stand-in claims nothing.** With it, a request for a maqam produces a performance
  whose `maqam_id` is `null`: the audio was not retuned, so the manifest does not say it was, and
  a warning says the same.
- **The drone** (contract 1.1). For a maqam whose backing is `reduced`, the pipeline asks the
  maqam engine for `drone(tonic_hz, duration_s, sample_rate, maqam=spec)` and hands the result
  to the mix. An engine without a drone, or a drone that fails, costs the performance nothing:
  the mix has none and a warning says so. This path is tested with a fake engine; the real one
  is Phase 5's.
- **The pitch stand-in is not a measurement tool.** It exists so `pitch.json` and the expression
  track have content. On the two built-in test tones through all five timbres used in the tests,
  its note medians were right in every case and at most 51 of 1,089 frames were off (measured
  while choosing its tie-break threshold). It has not been tried on a human voice.
- One conversion per (excerpt, persona) serves every maqam: the voice stage runs before the maqam
  stage and its result is cached, so changing the maqam never calls a provider again.
- A remote conversion can come back slightly late (codec delay). The pipeline re-aligns an
  `elevenlabs` result to the original vocal by matching loudness changes on a 5 ms grid before
  the later stages use it. This has only been exercised on the fake server's artificial delay.
- Final audio is WAV by default: exact timing for the lip-sync cues and no second lossy encode
  after the provider's MP3. `STUDIO_OUTPUT_FORMAT=mp3` is there for a smaller demo pack.

### Vocal separation

**Which sources are separated.** A library track is a full song and is separated. A recording is
taken to be a clean, unaccompanied vocal (the roadmap's safe input) and is passed through, unless
the server is started with `STUDIO_SEPARATE_RECORDINGS=1`. The built-in test tones are vocals by
construction.

**How it is built.** PyTorch and Demucs are large, so they are kept out of the Studio's own
environment. They are installed into `services/studio/.venv-separation`
(`requirements-separation.txt`), and for each song excerpt the Studio starts
`separation/worker.py` there as a separate program: a WAV goes in, four WAV stems (`vocals`,
`drums`, `bass`, `other`) come out. The Studio never imports PyTorch, and a default test run
never starts it.

- **Weights.** `worker.py fetch` is the only step that uses the network. It downloads the
  `htdemucs` weights once, as safetensors files, from the Hugging Face repository of the Demucs
  author (`adefossez/HTDemucs`, the place Demucs itself looks first), without an account or
  token, pins the revision it fetched, and records each file's size and SHA-256 in
  `models/htdemucs.json`. Fetched here on 20 December 2026: revision
  `cbc8a9b1a87023b7fd74e7b3412e6321c0eab003`, one weights file of 84,025,440 bytes with SHA-256
  `d9fa1413…576dd` (it matches the repository's own listing) and a 21-byte configuration file,
  in 26 s.
- **Separating uses no network.** The worker refuses every socket while it separates, checks the
  files against the recorded SHA-256 first, and loads a weights file only if it names one of
  Demucs' own model classes. It runs with a minimal environment: no `STUDIO_*` setting and no
  key is passed to it.
- **The same input gives the same stems.** Random time shifts are off, and the Studio always
  answers from the files in its cache, so a first run and a later hit return identical samples.
- **Stems are cached by content** under `var/stems/`. The same excerpt is never separated twice,
  and an identical request keeps finding its earlier voice conversion, because that cache key
  depends on the vocal's bytes.
- **When it is not installed, or fails,** the song is passed through whole, the performance
  carries a warning such as `The song was not separated into stems (the separation environment
  is not installed); the whole mix was treated as the vocal.`, and nothing is sent to
  ElevenLabs. Availability is asked again for every song, so installing the environment needs no
  restart. An unexpected failure inside the worker is named by its kind only; its full text goes
  to the Studio's console, not into the performance.

Installed and tested on 20 December 2026 (Python 3.11.18, macOS arm64): torch 2.16.0,
demucs 4.1.0, numpy 2.4.6, soundfile 0.14.0, safetensors 0.8.0, huggingface_hub 2.8.0. The
worker is written against Demucs 4.1, which loads safetensors files; older releases do not.

**Measured** on this machine (Apple M4 Pro, 48 GB) on 20 December 2026, after the recognition
benchmark had finished, with 4 CPU threads, on thirty 15-second excerpts (starting 5 s in) of
library tracks whose licence allows changes:

| What | Result |
|---|---|
| Time in the model, per excerpt | 2.55 / 2.61 / 2.76 s (shortest / median / longest) |
| Whole call, including starting the worker and loading the model | 3.18 / 3.24 / 3.41 s |
| Same excerpt again (cache hit) | at most 7 ms, identical samples |
| Separating the same excerpt again from scratch | difference 0.0 |
| Stems against the mix: energy of (mix − sum of the four stems) relative to the mix | −44.5 / −29.75 / −12.5 dB (best / median / worst) |
| Length of every stem | equal to the mix |
| A full performance of a separated song with the local voice, stems cached | 0.16 s, no warnings |
| Apple GPU (`STUDIO_SEPARATION_DEVICE=mps`), three excerpts | 2.65 s for the first, then 0.91 and 0.93 s; repeat difference 0.0 |

Read the residual row for what it is: the four stems are mixed down to mono and do not add up
to the mix exactly, and in the worst excerpt the difference is only 12.5 dB below the mix.
**Nobody has listened to a stem yet.** The numbers show that separation runs, repeats exactly
and is fast enough for a 15-second preview; they do not show how clean the vocal sounds.

**No singing, no credits.** After separation the Studio measures how much of the excerpt's
energy is in the vocal stem. Below `STUDIO_MIN_VOCAL_SHARE` (1 %) the excerpt is not sent for
paid conversion, and the performance says
`Almost no singing was found in this excerpt: the vocal stem holds 0.3 % of its energy, so the persona has little to sing.`
(with the measured figure). The same goes for a recording quieter than −50 dBFS. Where the 1 %
comes from: in the thirty excerpts above, nine had 0.4 % or less of their energy in the vocal
stem, none lay between 0.4 % and 2.2 %, and twenty-one had 2.2 % or more, so 1 % sits in the
gap. Whether those nine are instrumental passages was not checked by ear, and thirty excerpts
are a small sample.

**Open point: the licence of the weights.** Demucs is MIT-licensed (its package metadata and
licence file). The repository the weights come from carries no licence tag of its own; its
description only says that these are the weights of Demucs' `htdemucs` model. Treating them as
covered by Demucs' licence is an assumption. The weights are not in this repository and are
fetched by whoever installs the environment, but the point belongs in `NOTICE.md` and is the
team's to accept (section 12).

## 6. Library tracks and licences

A persona singing a song is a modified version of it. The Studio reads each track's licence from
`services/api/data/tracks.json` (read only) and classifies it before anything else happens,
including before separation. Measured on the current file (500 tracks; `tests/test_api.py`
asserts these counts):

| Verdict | Tracks | What happens |
|---|---|---|
| allows changes (Creative Commons without ND, or CC0 / public-domain mark) | 213 | accepted |
| No-Derivatives | 241 | `license_forbids_changes`, always |
| unverified | 46 | `license_forbids_changes` until the team clears the licence |

The 46 unverified tracks are 44 marked "Public Domain / Sound Recording Common Law Protection",
one "Noncommercial Sampling Plus" and one custom licence. The Studio cannot show that these allow
modified versions, so it refuses them. That is a judgement for the team, not for code: to clear a
licence, list its URL prefix in `STUDIO_EXTRA_ALLOWED_LICENSES`. A No-Derivatives licence cannot
be cleared that way. None of these rules was loosened in this round of work.

One limit on library songs is outside the Studio's control: ElevenLabs' copyright check may
refuse a real song whatever its licence (roadmap section 3.1). The team's own unaccompanied
recordings remain the safe input for a live conversion.

## 7. Voice providers

All four sit behind the contract's `VoiceProvider` protocol and are reported by `/health` and
`/v1/personas`.

| Provider | Origin label | What it is |
|---|---|---|
| `mock` | `mock` | A tremolo on the input, deterministic. For development and tests. It is not a voice. |
| `local-dsp` | `local` | A free timbre change: the spectral envelope is warped by the persona's `formant_ratio`, tilted, and optionally transposed (STFT, NumPy only). **It is not voice conversion**: it colours the same singer, it does not make another one. It is the fall-back, and it is labelled `local` everywhere. |
| `elevenlabs` | `live` or `cached` | Voice Changer v2 in singing mode. Shipped switched off; see below. |
| `seed-vc` | none yet (it would be `local`) | A placeholder that always reports "not installed". What it would take to make it real is in [`SEED_VC.md`](../services/studio/SEED_VC.md): the project is archived, code and weights are GPL-3.0, the singing path needs about 2.49 GB of weights, and the only speed figure for a Mac is from an M1. Nothing of it was downloaded. |

### The ElevenLabs provider

Written from the public API reference, capability page and error reference, read on 19 and
20 December 2026:

- `POST {base}/v1/voice-changer/{voice_id}?output_format=mp3_44100_128`, header `xi-api-key`,
  multipart fields `audio`, `model_id`, `voice_changer_mode`, `seed`, and where set
  `pitch_shift_semitones` and `remove_background_noise`. `mp3_44100_128` is the output format the
  Free plan is documented to allow (roadmap section 3.1).
- `GET {base}/v1/user/subscription` for `tier`, `character_count`, `character_limit`,
  `next_character_count_reset_unix`, `max_credit_limit_extension` and the related fields.

A call is sent only if **all** of these hold, each checked in code and covered by a test:

1. `STUDIO_ELEVENLABS_LIVE=1` for this run.
2. The request said `allow_live: true`. The provider needs a permit that only such a request
   receives, so a code path that forgets to ask cannot reach the network.
3. A base URL, a key and the persona's `voice_id` are all present.
4. The target is allowed: a server on this machine, or, only while live is on, an `https` host
   under `elevenlabs.io`. Anything else is refused before a connection is opened, so the key
   cannot be sent elsewhere by a typing mistake in the base URL. Redirects are not followed.
5. The account, read just before the call, is on the `free` tier with no credit-limit extension,
   no open invoice and no overage, and is not disabled. Otherwise live mode is refused (contract
   section 6). The account is read again after every call, so a plan that changes during a call
   stops the next one.
6. The ledger accepts the estimated cost (below).
7. The excerpt is a vocal worth converting (point 3 at the top of this document).

A POST is never retried: a retry could be charged twice.

**Errors.** ElevenLabs documents two error formats, a current one
(`{"detail": {"type", "code", "message", "status", "request_id", "param"}}`) and an older one
(`{"detail": {"status", "message"}}`), plus a list of field errors for HTTP 422. The provider
does not trust the answer to have either shape: it searches the body for the documented
identifiers and falls back on the HTTP status. Its own message names the status and the
identifier, for example `(HTTP 403, insufficient_permissions)`, and never repeats text from the
body. Each failure becomes one of three codes:

| ElevenLabs says | The Studio's code |
|---|---|
| the audio is copyrighted material (HTTP 400, `copyrighted_material_detected`) | `copyrighted_material` |
| the account's credits are used up (`insufficient_credits`, `quota_exceeded`) | `budget_exceeded` |
| everything else: a key that is not accepted or lacks a permission, a plan or account refusal, "unusual activity", a voice or model that does not exist, a request it will not take, busy or rate-limited (HTTP 429), a server error, a redirect, a timeout, a broken connection, a 200 that is not audio | `provider_unavailable` |

**Simulated mode.** If the base URL is a server on this machine, the Studio knows it is talking
to a test server. Results are then labelled `mock`, never `live`, the ledger books them under a
separate account, and `/v1/credits` reports `source: "mock"`. A fake server can therefore never
produce a performance that claims to be an ElevenLabs conversion.

### Credit safety, rule by rule (contract section 6)

| Rule | How |
|---|---|
| Nothing is spent by default | Conditions 1 to 3 above. With the shipped defaults there is no URL to call. |
| 15-second previews | Longer excerpts are `too_long` unless `allow_long`; never more than 300 s. |
| Never regenerate | Cache key = SHA-256 over the vocal file's hash, provider, model, voice id, mode, seed and parameters. A hit is served from `var/cache/` with origin `cached` and zero credits, needs no `allow_live`, and works with live mode off. A failure is never cached. |
| Hard limits | The SQLite ledger (`var/ledger.sqlite3`) reserves the estimate **before** the call, in one transaction, so two requests cannot both pass. An ordinary call may not take the period's spending above cap − reserve, nor leave the account with less than the reserve; presentation mode may use the reserve, up to the cap; no call may cost more than the account has left. |
| True cost | `character_count` is read before and after each call, failed or not; the difference is what the ledger records and what `credits_charged` reports. If the second read fails, the call counts at its estimate. |
| No paid billing | Condition 5. `/health` and `/v1/credits` then show `live: false` with the reason. |
| Fallback | With `provider: "auto"`, any refusal or failure falls through to `local-dsp`. The reason is always in the log and in the ledger's `events` table, and in the performance's `warnings` when the request had allowed live conversion. |
| Honest labels | `origin` is `live` or `cached` only for `elevenlabs`; the contract types refuse any other combination. Only those performances carry the attribution `Voice conversion: elevenlabs.io`. |
| Presentation mode | The reserve is opened only by starting the server with `STUDIO_PRESENTATION=1`. No request field can set it; a field of that name in a request is ignored. `GET /v1/credits` reports it. |
| No credits on a non-vocal | Condition 7. |

The ledger's "month" is the account's own billing period: each row stores the reset time read
from the account, and counts for as long as that time is in the future.

The third independent stop of the contract, the key's own credit limit, is set on ElevenLabs'
side by whoever creates the key. The Studio cannot set or check it; the setup guide says what to
choose and that its availability on the Free plan is unverified.

## 8. Tests

```bash
cd services/studio && .venv/bin/python -m pytest
```

**270 passed and 3 skipped in 54.01 s** on 20 December 2026, single-threaded. They need no
network, no other phase and no audio files. The three skipped tests run the real Demucs model
and are opt-in (below).

- **A network guard is active in every test.** Socket connections and name lookups are patched;
  any attempt to reach a host that is not this machine fails the test that made it.
- **The fake ElevenLabs server** (`tests/fake_elevenlabs.py`) runs on `127.0.0.1` and answers
  with the documented shapes. It keeps a credit balance and charges at a different rate from the
  Studio's estimate on purpose, so the tests can tell a measured cost from an assumed one. Its
  numbers are test fixtures, not ElevenLabs' prices. A test can script any answer at all, so the
  Studio's handling does not depend on the documented shapes being right.
- **The failure matrix** (`tests/test_elevenlabs_failures.py`): 67 ways a call to ElevenLabs can
  go wrong, each driven through the Studio's HTTP API over a real local socket. They cover every
  identifier in ElevenLabs' error reference in both formats, and beyond it: the key and its
  permissions (8), credits (3), the plan and the account (11), copyrighted audio (3), a voice,
  model or endpoint that is not there (4), a request ElevenLabs will not take (13), busy (5),
  ElevenLabs down (5), the connection (6), a 200 that is not a conversion (4) and an account
  that cannot be read (5). In 48 of them the voice changer is reached once; in 19 the failure is
  found before anything is sent. For every one the same six things are checked:
  1. with `provider: "auto"` the performance is still made, with the local voice, and a warning
     says why;
  2. with `provider: "elevenlabs"` the request fails with the contract's code for that reason;
  3. the voice changer is called at most once per request: a POST is never repeated;
  4. the ledger holds exactly what the account was charged, including for a call that failed;
  5. neither the API key nor text from the provider's answer reaches a response or a file;
  6. once the fault is gone the same request is converted: a failure is never cached.
- **Separation** (`tests/test_separation.py`) uses a fake worker, so no test starts PyTorch: the
  cache, the minimal environment handed to the worker (no secrets), a worker that fails, hangs
  or answers nonsense, changed weights, a worker that tries to open a connection, songs against
  clean vocals, the pass-through with its warning, and that neither a whole mix nor an excerpt
  without singing is ever sent for paid conversion.
- **The real model** is tried by three more tests, which need the separation environment and the
  weights:

  ```bash
  STUDIO_TEST_REAL_SEPARATION=1 .venv/bin/python -m pytest tests/test_separation_real.py
  ```

  3 passed in 6.97 s on 20 December 2026, with `STUDIO_LIBRARY_AUDIO_DIR` pointing at the
  library previews: the environment reports what it is, a synthetic song comes back as four
  stems that add up and repeat exactly, and a licence-cleared library song is sung while a
  No-Derivatives one is refused before separation.
- Also covered, as the task asked: an identical request makes no second provider call; live mode
  is off by default and a request without `allow_live` never reaches the provider; the cap and
  the live reserve hold; origin labels; persona loading, the registry commands and the
  voice-design text lengths; the HTTP API over a real local socket.

What the tests cannot show: that the real service behaves as its documentation says.

## 9. Contract 1.1: the six requests, and how each was adopted

The first version of this document asked the coordinator for six changes. All six were accepted
in contract 1.1 (20 December 2026), which only adds to 1.0. The Studio picked it up by merging
the local branch `persona/shared-contracts` into its own and follows it as below. There are no
open change requests.

| Request | Contract 1.1 | In the Studio |
|---|---|---|
| A fifth persona must not need a change to a closed list | a persona id is a lower-case slug and the name of its folder | the registry and the `personas` commands (section 3); a test adds a fifth persona and sings as it |
| Somewhere to put a warning | optional `warnings` on `StudioJob` and `Performance` | section 4; left out when empty |
| Estimates for a real excerpt | optional `source`, `start_s`, `seed`, `allow_live`, `allow_long` on an estimate | section 4; these were already accepted and are now part of the contract |
| `internal_error` | in the list of error codes, status 500 | the Studio's table is checked against the contract's list at import time |
| The drone | `maqam.drone(tonic_hz, duration_s, sample_rate, *, maqam=None, level=0.2)` | section 5; optional, with a warning when it cannot be made |
| Presentation mode | a server-side switch, reported read-only in the credits | `STUDIO_PRESENTATION=1`; `ledger.presentation` |

Two points this phase raised about the coordinator's own documents were settled on 20 December
2026, and those documents are merged here as they now stand:

- the contract's section 1 gives the size of PyTorch and Demucs as measured in section 5 (an
  810 MB environment and 86 MB of weights, about 0.9 GB to download);
- the roadmap's section 3.1 was right about the copyright refusal, and an earlier version of this
  document was wrong to say its identifier could not be found. The Voice Changer capability
  page, under "Key facts", says a request whose audio matches copyrighted material "returns a
  400 error with the status `copyrighted_material_detected`" (read again on 20 December 2026).

## 10. For Phase 6

- **README.** Add the four commands of section 1, the three optional ones for separation, and
  the sentence that the Studio is local only and needs no key to run.
- **`.env.example`.** `services/studio/.env.example` is complete, including the separation
  settings. If the root gets one, point to it instead of repeating the key's name in a second
  place.
- **`NOTICE.md`.**
  - The Studio's own environment (`services/studio/.venv`, from PyPI): fastapi 0.168.3 (MIT),
    uvicorn 0.58.0 (BSD-3-Clause), numpy 2.4.6 (BSD-3-Clause), soundfile 0.14.0 (BSD-3-Clause)
    with its bundled libsndfile 1.2.2 (LGPL-2.1), python-multipart 0.0.37 (Apache-2.0),
    httpx 0.29.0 (BSD-3-Clause); for tests, pytest 9.2.0 (MIT).
  - The separation environment (`services/studio/.venv-separation`, from PyPI, optional and not
    part of the repository): torch 2.16.0 (BSD-3-Clause; its wheel declares bundled parts under
    Apache-2.0, BSD-2-Clause, BSL-1.0, ISC, MIT and Zlib), demucs 4.1.0 (MIT, by Alexandre
    Défossez), and what Demucs brings with it, among them safetensors 0.8.0 and
    huggingface_hub 2.8.0 (Apache-2.0), julius 0.2.8, einops 0.8.2 and PyYAML 6.0.5 (MIT),
    lameenc 1.9.0 (LGPL-3.0-or-later), tqdm 4.70.2 (MPL-2.0 and MIT) and sphn 0.2.1, whose
    package metadata states no licence and which was not looked into further.
  - The `htdemucs` weights: source, revision and SHA-256 as in section 5, with the caveat that
    their repository states no licence of its own.
  - The ElevenLabs attribution line and the fact that no ElevenLabs output is in the repository
    belong there too once a conversion exists.
- **The real packages.** `services/studio/.venv/bin/pip install -e ../../packages/maqam -e
  ../../packages/visemes` (whatever their install names are; the Studio imports them as `maqam`
  and `visemes`). Then `/health` must show their names instead of `stand-in`, and a request for
  a maqam must come back with its `maqam_id` set. If either pulls in a large dependency, that is
  a download to ask the user about. The drone is asked for only when a maqam's backing is
  `reduced`. Phase 5's hand-over note says its package needs SciPy and pyworld, which pip
  compiles on this machine; that was not tried here, and the Studio's own requirements stay
  without them. The engine's own warnings (a doubtful tonic, for one) already reach
  `performance.warnings`.
- **The web app.** It needs the Studio's address (`http://127.0.0.1:8100`) from its own
  configuration; the Studio already allows the origins `http://localhost:3000` and
  `http://127.0.0.1:3000`. Show `origin` on every performance; show the attribution when it is
  not `null`; **show `warnings` when a job or a performance has them**; show the credit meter
  from `/v1/credits` only on the laptop, with `ledger.presentation` if it helps the presenter;
  send `allow_live` only from an explicit action by the presenter. Treat `provider_unavailable`
  as "try again or use the local voice", and `budget_exceeded` as "the credits are the limit".
- **Demo packs.** Copy `var/performances/<id>/` folders as they are and write the `index.json`
  the contract describes. The Studio does not write `index.json`.
- **Library audio.** Set `STUDIO_LIBRARY_AUDIO_DIR` (section 2).
- **Separation on the presentation laptop.** Either install it there (section 1) or make every
  library performance beforehand: a performance already in a demo pack needs no separation.
- **Before any live call**, with the team: follow `services/studio/ELEVENLABS_SETUP.md`. Its
  section 7 is the first contact with ElevenLabs: a read of the subscription that converts
  nothing, then one five-second excerpt.

## 11. What is assumed, and what only a real call can settle

- **Error bodies.** The two formats in section 7 are documented. Two error pages could not be
  read (HTTP 403 to the page reader). The copyright refusal is documented on the Voice Changer
  capability page as HTTP 400 with the status `copyrighted_material_detected`; the page does not
  show the body, so which of the two formats carries it is not known. Two things are documented
  only in part: the "unusual activity" block (its message is; its status and identifier are
  not) and a missing key permission in the older format. The provider matches all three by
  identifier **and** by status or wording, and the tests feed it each variant. An error it does not recognise is treated as a failure and, with `auto`, falls
  through to `local-dsp`.
- **The key's permissions.** Which permission each of the two calls needs is not documented. The
  setup guide gives the closest match by name and says it is unverified.
- **The cost.** 1,200 credits per minute is a documented figure, not a measurement. How a short
  excerpt is rounded and whether a failed call is charged are not documented.
- **Free-plan limits** on the API (output format, whether a key can carry a credit limit, whether
  designed voices work with the Voice Changer on Free) are as the roadmap records them:
  documented or unverified, never tried.
- **Sound.** Nobody has listened to anything yet: not to the local timbre change, not to the
  realignment, not to a separated stem. All three are checked by numbers only.
- **The 1 % vocal share** rests on thirty excerpts (section 5).
- **The weights' licence** (section 5).

## 12. What only the team can do

1. Everything in `services/studio/ELEVENLABS_SETUP.md`: create the Free account with no card on
   file (one person holds it), switch off data use for training, create the restricted key, put
   it into `services/studio/.env` by hand, and design the voices from the briefs in `voice.json`
   (three slots for four personas: roadmap section 8, decision 4). **A key is never pasted into
   a chat, a ticket, a commit or a log, and a key that has been exposed anywhere is revoked and
   replaced before any use.**
2. Approve every action that spends credits: voice design, the first test call, each batch of
   the demo pack, and switching `STUDIO_ELEVENLABS_LIVE` and `STUDIO_PRESENTATION` on.
3. Listen: to the separated stems, to the local voices, and, once it exists, to a converted
   excerpt in Arabic and in English. No number in this document replaces that.
4. Decide whether the 46 unverified library licences may be used (section 6). Until then they
   stay refused.
5. Accept or reject the assumption about the licence of the `htdemucs` weights (section 5).
6. Decide about a Seed-VC trial (`services/studio/SEED_VC.md`, section 7): not now, or a
   time-boxed trial outside the repository, which needs a download of about 2.49 GB and a
   decision on the reference voice first.
7. Decide the open points of roadmap section 8: presentation date, account holder, Arabic
   recordings, which three personas get voices, avatar style, landing Phase 1.

## 13. Phase 6: what was added and checked (20 December 2026)

- **The real packages are installed** next to the Studio (`pip install -e ../../packages/maqam -e
  ../../packages/visemes`). `/health` names them (`maqam 0.1.0`, `visemes 1.0.0`), and
  `tests/test_real_stages.py` runs the pipeline through them; the other tests keep the stand-ins
  through the `stand_in_stages` fixture.
- **Demo pack.** `python -m studio.pack --out DIR [--from DIR] [--id ID …] [--origin …]
  [--with-samples] [--with-pitch]` copies finished performances into a folder with an `index.json`
  the website can read. It validates each manifest against the contract, leaves out mock results
  and the built-in test tones unless asked, replaces only a pack it made earlier, and refuses a
  folder that holds anything else. Twelve local-voice performances (four personas, as sung and two
  maqamat each) made a pack of 1,636 KB; each took 1.2 s as sung and 2.9–3.3 s with a maqam, once the
  song's separation was cached. Publishing a pack is not done here: it is derived audio.
- **Website panel.** `apps/web/src/components/stage/StudioPanel.tsx` talks to this service from a
  browser on the same machine (`STUDIO_CORS_ORIGINS` must name the website's address when it is
  not `localhost:3000`). It shows the credit meter from `GET /v1/credits`, asks `POST /v1/estimate`
  before a live request and shows the answer for confirmation, follows the job, and offers the
  local voice when a request fails.
- **Rehearsal with the network off.** Run against `tests/fake_elevenlabs.py` on a loopback port
  (the Studio labels such results `mock`, never `live`): the estimate was 120 credits and the
  ledger recorded the 138 the fake charged; the same request again came from the cache at no
  cost; after the fake was stopped the cached request still played, and a new one was sung by the
  local voice with the notice "ElevenLabs was not used (provider_unavailable): ElevenLabs could not
  be reached (ConnectError)". Nothing in this run reached ElevenLabs.
- **Wording.** The engine's tonic notice now ends "If that is wrong, set the tonic yourself."
- **Still open:** everything in sections 11 and 12: a real conversion (needs the account and the
  owner's go-ahead) and judging the results by ear.

## 14. Contract 1.2 and the presenter's tools (20 December 2026)

Contract 1.2 only adds to 1.1 (`docs/STUDIO_CONTRACT.md` has the exact shapes):

- **`GET /v1/tracks`** lists the library songs the Studio may change: the licence check of section 6
  accepts them and their preview file is in the library folder. Against the real library it
  answered `eligible: 213, total: 500`, in 0.24 s the first time and 0.013 s after that. The
  website searches this list in the browser.
- **`GET /v1/tracks/{id}/audio`** serves that song's 30-second preview from this laptop, with
  `Range` support, so the original can be heard with the network off. An unknown or refused id,
  and anything that is not an id from the list, is a 404.
- **`singing`** on each listed song says where its singing is. `python -m studio.singing` separated
  every eligible preview once on this laptop and wrote the numbers to `studio/singing.json` (no audio
  is kept). The page lists songs with singing first, marks the others "little singing", and opens a
  song at its best 15 seconds. Of the 213 songs, 125 have singing and 88 little or none; on 24 songs
  generated at random earlier, the mark agreed with the Studio's own warning every time. Run it again when the library changes; it only measures new songs.
- **`original_url`** in a performance manifest names `original.mp3` (or `.wav`) next to it: the
  unchanged excerpt, same start and length, cut before separation. The Stage plays it for the
  comparison with the converted version. Performances made before 1.2 have none. `studio.pack`
  copies it into a pack.
- **`python -m studio.account`** is a read-only look at the ElevenLabs account behind the key:
  plan, credits left, the voices saved in the account and which persona has one. It sends GET
  requests only, and prints nothing of the key. A key that lacks the permission to read the
  account (`user_read`) cannot pass the Free-plan check, so the Studio will not spend with it;
  listing voices needs `voices_read`. It has been tested against the stand-in server only.
- **Mix.** The backing is lifted towards 3 dB under the vocal, but never more than 6 dB above its
  balance in the recording. Without that limit, a song that is only voice and one instrument had the
  almost silent rest of its separation amplified by up to 51 dB, as noise.
- **Disconnect AirPods before presenting.** In two rehearsals a song stopped just after it started.
  The macOS log shows why: the AirPods software had sent a Pause command to whatever was playing.
  The page shows Play again and a tap carries on.
- **`scripts/stage-demo.sh`** starts the Studio, the recognition API and the website together and
  stops them on Ctrl+C. `--live` switches ElevenLabs on for that run; a request still needs its
  tick-box and the confirmation.
- **Voices.** The documentation, read again on 20 December 2026, says that default voices are closed
  to accounts created after March 2026 and that Voice Library voices cannot be used through the
  API on the Free plan. A persona can therefore be converted only with a voice designed in the
  team's own account (section 5 of `services/studio/ELEVENLABS_SETUP.md`), and Free has three
  slots for four personas.

## 15. Ready for the real key: voice design, the first conversion, provenance (20 December 2026)

Checked against the current ElevenLabs documentation (sources in
[`ELEVENLABS_RUNBOOK.md`](ELEVENLABS_RUNBOOK.md)): `eleven_voice_changer_v2` and
`voice_changer_mode=singing` exist and are sent as multipart form fields, as the provider already
did; the output format `mp3_44100_128` is the default; the pricing page gives 1,000 credits a minute
(the Studio keeps planning with 1,200). No API key exists on this machine and nothing contacted
ElevenLabs.

- **`python -m studio.voice_design design|save`** designs a persona's voice through the API
  (`POST /v1/text-to-voice/design`, then `POST /v1/text-to-voice`) and writes the new `voice_id`
  into `voice.json`. Dry run unless `--yes` or a typed `yes`; Free-plan and ledger checks first;
  the design call is a ledger row with purpose `voice-design`; previews and `design.json` go to
  `var/voice-design/<persona>/<time>/`. Rashed's description now says "traditional Gulf tarab" and
  describes timbre only (348 characters).
- **`python -m studio.trial`** makes the first 15-second singing performance with the real
  pipeline and every gate of a Stage request, after a dry run. It picks a CC0, fully sung library
  track from `singing.json` (020086 today) or takes `--track` / `--upload-id`.
- **Provenance.** `performance.json`, and so `StudioJob.performance`, carries a Studio field
  `provenance` (`studio/provenance.py`): `label` is `elevenlabs-live`, `elevenlabs-cached`,
  `local-dsp` or `mock`, with `provider`, `origin`, `model`, `voice_id`, `mode`, `seed`,
  `generated_at`, ElevenLabs' `request_id` and `character_cost` headers, `credits_charged`,
  `cache_key` and `simulated`. The cache keeps the same data in `meta.json`, so a cached result
  shows the original request id. A result from the localhost test server is `mock` with
  `simulated: true`. Readers that do not know the field ignore it, so the contract mirrors are
  unchanged and `studio.pack` copies it into a pack.
- **The key** is checked end to end by `tests/test_key_redaction.py`: loaded from a `.env` file, it
  appears only in the `xi-api-key` header, never in the scripts' output, logs, HTTP answers, error
  messages or any written file.

**Contract change request.** Add `Performance.provenance` (optional, `object | null`, absent before
1.4) with the shape above to `STUDIO_CONTRACT.md` and both mirrors, so the Stage can type it. Until
then the Stage can read `performance.provenance?.label` and fall back to `origin`.
