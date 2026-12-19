# The Studio service (Phase 3)

The Studio is the local service that turns a short vocal excerpt into a persona's performance:
audio, lip-sync cues, expression cues, pitch and a manifest. It runs on the presenter's laptop
only, binds to `127.0.0.1`, and is never deployed. It implements `docs/STUDIO_CONTRACT.md`
sections 4 to 6; the reasons behind the design are in `docs/PERSONA_ROADMAP.md` sections 3.1 and 5.

**State on 19 December 2026:** the service runs, a mock or local performance can be made end to
end, and the ElevenLabs provider is written but has **never contacted ElevenLabs**. There is no
account and no key. Nothing in this folder can spend a credit as shipped.

## 1. Run it

```bash
cd services/studio
/Applications/anaconda3/envs/anyspeed/bin/python -m venv .venv      # its own virtualenv; never install into the conda env
.venv/bin/pip install -r requirements-dev.txt -e ../../packages/contracts
.venv/bin/python -m pytest          # 158 tests, no network
.venv/bin/python -m studio          # http://127.0.0.1:8100
```

No `.env` file is needed: with none, live conversion is off and the service uses its local
providers. The virtualenv measured 103 MB after installation.

A mock performance, start to finish (run on 19 December 2026 against the service started as above):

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
| `STUDIO_PRESENTATION` | `0` | `1` lets live calls draw on the reserve. For the presentation only. |
| `STUDIO_CREDITS_PER_MINUTE` | `1200` | Rate used for estimates until a real call has measured the cost. |
| `STUDIO_ELEVENLABS_TIMEOUT_S` | `120` | Time limit of one call to the provider. |
| `STUDIO_PORT` | `8100` | Port on `127.0.0.1`. The host is fixed. |
| `STUDIO_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Browser origins that may use the Studio. |
| `STUDIO_DATA_DIR` | `services/studio/var` | Cache, ledger, uploads, performances. Git-ignored. |
| `STUDIO_PERSONAS_DIR` | `personas` | The persona folders. |
| `STUDIO_TRACKS_JSON` | `services/api/data/tracks.json` | The library's track list, read only. |
| `STUDIO_LIBRARY_AUDIO_DIR` | `data/library/previews` | Folder holding the library audio, named as in each track's `audio_file`. |
| `STUDIO_OUTPUT_FORMAT` | `wav` | `wav` or `mp3` for the final audio. |
| `STUDIO_MAX_UPLOAD_MB` | `50` | Largest upload. |
| `STUDIO_SEPARATOR` | `pass-through` | `demucs` is an interface only (section 5). |
| `STUDIO_EXTRA_ALLOWED_LICENSES` | empty | Licence URL prefixes the team has cleared by hand, comma-separated (section 6). |

Where the defaults come from:

- **8,500 and 1,800** follow the budget plan in roadmap section 5.5: 10,000 credits a month, less
  about 600 for voice design (done on the ElevenLabs site, outside the Studio) and about 900
  unallocated, with about 1,800 kept as the live reserve.
- **1,200 credits per minute** is the higher of the two documented Voice Changer prices (roadmap
  section 3.1: 1,000 per minute on the pricing page, about 1,200 on the API pricing page). It is
  a planning figure. The ledger records what each call really cost.
- **50 MB** and the five-minute ceiling for `allow_long` are the documented input limits of the
  Voice Changer (roadmap section 3.1).

`STUDIO_LIBRARY_AUDIO_DIR` has to be set by whoever runs the Studio: this worktree holds no
library audio, so a library track that passes the licence check answers `not_found` until the
variable points at the folder with the preview files.

## 3. Personas and `voice.json`

A persona is a folder: `personas/<id>/persona.json` (frozen, owned by the coordinator), the
Studio's `personas/<id>/voice.json`, and later Phase 4's `avatar.json`, which `GET /v1/personas`
passes through untouched. The folders are scanned on every request, so adding or editing one
needs no restart and no code change. A folder whose `persona.json` does not validate is left out
(the reason is logged at start-up) instead of stopping the service; a persona whose `voice.json`
is missing or invalid is still listed, with that reason against every provider except `mock`.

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
  lengths: prompts of 288, 314, 267 and 246 characters and preview texts of 109, 113, 113 and 113
  characters (Rashed, Layan, Zayn, Nova). The roadmap's budget (section 5.5) counts 100
  characters per design attempt, so these previews are slightly over that plan; whoever designs
  the voice can shorten them if the form allows it.
- `local-dsp` holds the free timbre settings: `formant_ratio` moves the vocal-tract colour (below
  1 is darker, above 1 brighter), `tilt_db_per_octave` tilts the spectrum, `pitch_semitones`
  transposes. Current values: Rashed 0.88 / −1.5, Layan 1.10 / 0.5, Zayn 1.04 / 1.5, Nova
  1.07 / −0.5. They were set from the voice briefs and have not been judged by a listener.
- The personas are original fictional characters. Nothing in these files names or describes a
  real person, and the brief says so to whoever designs the voice.

## 4. HTTP API

The paths and shapes are the contract's section 5 and the `Studio*` types in
`apps/web/src/lib/stage/contract.ts`. What the contract leaves open:

| Code | Status | When |
|---|---|---|
| `bad_request` | 400 | malformed body or field. 415 when a JSON endpoint gets another content type, 411 for an upload with no length, 403 for a non-local `Host` or a foreign `Origin` |
| `not_found` | 404 | unknown job, file, track, upload or path |
| `unknown_persona`, `unknown_maqam` | 404 | |
| `too_long` | 400 | more than 15 s without `allow_long`, or more than 300 s with it |
| `license_forbids_changes` | 403 | a No-Derivatives or unverified library track, or an upload whose stated licence forbids changes |
| `live_disabled` | 403 | `provider: "elevenlabs"` while live is off or `allow_live` is not `true` |
| `budget_exceeded` | 403 | the ledger or the account refuses the cost |
| `provider_unavailable` | 503 | the named provider cannot be used (no voice id, no key, Seed-VC not installed, network failure) |
| `copyrighted_material` | 422 | ElevenLabs refused the upload as copyrighted music |
| `upload_too_large` | 413 | |
| `internal_error` | 500 | an unexpected failure; not in the contract's list (section 9, request 4) |

Behaviour worth knowing:

- **`provider` defaults to `"auto"`**: ElevenLabs if a cached result exists or live conversion is
  permitted, otherwise `local-dsp`. An `auto` request always produces a performance and labels it
  honestly. **Naming a provider is strict**: if it cannot be used the request fails with the code
  above instead of quietly becoming something else.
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
- **Local only, enforced per request.** Besides binding to `127.0.0.1`, the service refuses a
  request whose `Host` is not local (DNS rebinding) or whose `Origin` is not one of
  `STUDIO_CORS_ORIGINS`, and JSON endpoints accept only `application/json`. Without this, any web
  page open in the presenter's browser could ask the Studio to spend credits.

`POST /v1/estimate` accepts five optional fields beyond the contract's request: `source`,
`start_s`, `seed`, `allow_live` (default `true`: an estimate answers "what if I agreed?") and
`allow_long`. With a `source`, `cached` is exact, because the cache key depends on the audio.
Without one, `cached` is always `false` (section 9, request 3). An estimate never calls a provider.

## 5. The pipeline, and what is real

Contract order: cut the excerpt → separate → convert the voice → extract pitch → apply the maqam →
mix → visemes. `GET /health` reports the implementation of each stage. Today:

```json
"stages": {"separate":"pass-through","voice":"auto: elevenlabs, then local-dsp","pitch":"stand-in",
           "maqam":"stand-in","mix":"numpy-rms","visemes":"stand-in"}
```

| Stage | Today | Real or stand-in | What replaces it |
|---|---|---|---|
| separate | `pass-through`: treats the input as a clean vocal, other stems silent | stand-in | Demucs `htdemucs`. `DemucsSeparator` is an interface only: PyTorch and Demucs are a download of about 3 GB (contract section 1) that needs the user's approval, and nothing imports them. |
| voice | `mock`, `local-dsp`, `elevenlabs` (off), `seed-vc` (placeholder) | see section 7 | |
| pitch | autocorrelation tracker in `studio/standins/maqam_standin.py` | stand-in | `maqam.extract_pitch` (Phase 5) |
| maqam | returns the vocal unchanged with a warning | stand-in | `maqam.retune` (Phase 5) |
| mix | vocal over the allowed backing stems, levels by RMS, NumPy | real | |
| visemes | mouth open and close from loudness, no vowel shapes | stand-in | `visemes.analyse` (Phase 4) |

- **The stand-ins are replaced automatically.** At start-up the Studio tries
  `import maqam` and `import visemes`. If a package imports and has the contract's functions, it
  is used and `/health` shows its name and version; otherwise the stand-in is. Installing the
  package into the Studio's virtualenv is the whole switch.
- **The maqam stand-in claims nothing.** With it, a request for a maqam produces a performance
  whose `maqam_id` is `null`: the audio was not retuned, so the manifest does not say it was.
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

## 6. Library tracks and licences

A persona singing a song is a modified version of it. The Studio reads each track's licence from
`services/api/data/tracks.json` (read only) and classifies it before anything else happens.
Measured on the current file (500 tracks; `tests/test_api.py` asserts these counts):

| Verdict | Tracks | What happens |
|---|---|---|
| allows changes (Creative Commons without ND, or CC0 / public-domain mark) | 213 | accepted |
| No-Derivatives | 241 | `license_forbids_changes`, always |
| unverified | 46 | `license_forbids_changes` until the team clears the licence |

The 46 unverified tracks are 44 marked "Public Domain / Sound Recording Common Law Protection",
one "Noncommercial Sampling Plus" and one custom licence. The Studio cannot show that these allow
modified versions, so it refuses them. That is a judgement for the team, not for code: to clear a
licence, list its URL prefix in `STUDIO_EXTRA_ALLOWED_LICENSES`. A No-Derivatives licence cannot
be cleared that way.

Two more limits on library songs, both outside the Studio's control: the pass-through separator
means a full song is treated as if it were a clean vocal (so until Demucs is approved, a library
track is only useful for testing the plumbing), and ElevenLabs' copyright check may refuse real
songs whatever their licence (roadmap section 3.1).

## 7. Voice providers

All four sit behind the contract's `VoiceProvider` protocol and are reported by `/health` and
`/v1/personas`.

| Provider | Origin label | What it is |
|---|---|---|
| `mock` | `mock` | A tremolo on the input, deterministic. For development and tests. It is not a voice. |
| `local-dsp` | `local` | A free timbre change: the spectral envelope is warped by the persona's `formant_ratio`, tilted, and optionally transposed (STFT, NumPy only). **It is not voice conversion**: it colours the same singer, it does not make another one. It is the fall-back, and it is labelled `local` everywhere. |
| `elevenlabs` | `live` or `cached` | Voice Changer v2 in singing mode. Shipped switched off; see below. |
| `seed-vc` | none yet (it would be `local`) | A placeholder that always reports "not installed". Seed-VC is GPL-3.0 and is kept outside this repository (roadmap section 3.2). |

### The ElevenLabs provider

Written from the public API reference and capability page, read on 19 December 2026:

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
   cannot be sent elsewhere by a typing mistake in the base URL.
5. The account, read just before the call, is on the `free` tier with no credit-limit extension,
   no open invoice and no overage. Otherwise live mode is refused (contract section 6).
6. The ledger accepts the estimated cost (below).

A POST is never retried: a retry could be charged twice.

**Simulated mode.** If the base URL is a server on this machine, the Studio knows it is talking
to a test server. Results are then labelled `mock`, never `live`, the ledger books them under a
separate account, and `/v1/credits` reports `source: "mock"`. A fake server can therefore never
produce a performance that claims to be an ElevenLabs conversion.

### Credit safety, rule by rule (contract section 6)

| Rule | How |
|---|---|
| Nothing is spent by default | Conditions 1 to 3 above. With the shipped defaults there is no URL to call. |
| 15-second previews | Longer excerpts are `too_long` unless `allow_long`; never more than 300 s. |
| Never regenerate | Cache key = SHA-256 over the vocal file's hash, provider, model, voice id, mode, seed and parameters. A hit is served from `var/cache/` with origin `cached` and zero credits, needs no `allow_live`, and works with live mode off. |
| Hard limits | The SQLite ledger (`var/ledger.sqlite3`) reserves the estimate **before** the call, in one transaction, so two requests cannot both pass. An ordinary call may not take the period's spending above cap − reserve, nor leave the account with less than the reserve; presentation mode may use the reserve, up to the cap; no call may cost more than the account has left. |
| True cost | `character_count` is read before and after each call; the difference is what the ledger records and what `credits_charged` reports. If the second read fails, the call counts at its estimate. |
| No paid billing | Condition 5. `/health` and `/v1/credits` then show `live: false` with the reason. |
| Fallback | With `provider: "auto"`, a quota, copyright, network or any other refusal falls through to `local-dsp`. The reason is logged and written to the ledger's `events` table. |
| Honest labels | `origin` is `live` or `cached` only for `elevenlabs`; the contract types refuse any other combination. Only those performances carry the attribution `Voice conversion: elevenlabs.io`. |

The ledger's "month" is the account's own billing period: each row stores the reset time read
from the account, and counts for as long as that time is in the future.

The third independent stop of the contract, the key's own credit limit, is set on ElevenLabs'
side by whoever creates the key. The Studio cannot set or check it.

## 8. Tests

```bash
cd services/studio && .venv/bin/python -m pytest
```

158 tests; 21.7 s on 19 December 2026, single-threaded under `nice -n 15` while the benchmark
occupied the machine. They need no network, no other phase and no audio files.

- **A network guard is active in every test.** Socket connections and name lookups are patched;
  any attempt to reach a host that is not this machine fails the test that made it.
- **The fake ElevenLabs server** (`tests/fake_elevenlabs.py`) runs on `127.0.0.1` and answers
  with the documented shapes. It keeps a credit balance and charges at a different rate from the
  Studio's estimate on purpose, so the tests can tell a measured cost from an assumed one. Its
  numbers are test fixtures, not ElevenLabs' prices.
- Covered, as the task asked: an identical request makes no second provider call; live mode is
  off by default and a request without `allow_live` never reaches the provider; the cap and the
  live reserve hold; the ledger equals the fake account's balance change exactly; every
  fall-through path (quota, copyright, server error, timeout, unreadable audio, paid tier);
  origin labels; persona loading; the HTTP API over a real local socket.

What the tests cannot show: that the real service behaves as its documentation says.

## 9. Contract change requests

The contract is frozen, so these are requests to the coordinator. Until they are decided the
Studio behaves as described here and stays within the contract as written.

1. **A fifth persona.** `PERSONA_IDS` is a closed list in both mirrors, so a new persona folder
   fails the `Persona` type and is skipped. The Studio itself needs no code change for a new
   folder; the list does. Request: either drop the closed list or state that adding a persona
   includes adding its id there.
2. **Nowhere to put a warning.** `StudioJob` and `Performance` have no field for "this fell back
   to local because …" or "the maqam step was a stand-in". Today the reason is in the log and the
   ledger's `events` table only. Request: `warnings: string[]` on `StudioJob`.
3. **Estimates without a source.** `StudioEstimateRequest` has no `source`, so `cached` cannot be
   exact. The Studio accepts the optional fields listed in section 4. Request: add them.
4. **`internal_error`.** Not in the contract's list of error codes; the Studio returns it with
   status 500 for an unexpected failure, as the recognition API does.
5. **The drone.** The roadmap mentions a drone under some maqamat, but no function in the
   contract produces one. The mix stage accepts an optional `drone` array and the pipeline passes
   none. Request: say which package provides it and with what signature.
6. **Presentation mode.** The live reserve is opened by the server setting
   `STUDIO_PRESENTATION=1`, because the request has no field for it. Request: confirm that a
   server switch is what is wanted.

## 10. For Phase 6

- **README.** Add the four commands of section 1, and the sentence that the Studio is local only
  and needs no key to run.
- **`.env.example`.** `services/studio/.env.example` is complete. If the root gets one, point to
  it instead of repeating the key's name in a second place.
- **`NOTICE.md`.** New runtime dependencies, all installed from PyPI into `services/studio/.venv`
  (versions installed on 19 December 2026): fastapi 0.168.3 (MIT), uvicorn 0.58.0 (BSD-3-Clause),
  numpy 2.4.6 (BSD-3-Clause), soundfile 0.14.0 (BSD-3-Clause) with its bundled libsndfile 1.2.2
  (LGPL-2.1), python-multipart 0.0.37 (Apache-2.0), httpx 0.29.0 (BSD-3-Clause); for tests,
  pytest 9.2.0 (MIT). The ElevenLabs attribution line and the fact that no ElevenLabs output is
  in the repository belong there too once a conversion exists.
- **The real packages.** `services/studio/.venv/bin/pip install -e ../../packages/maqam -e
  ../../packages/visemes` (whatever their install names are; the Studio imports them as `maqam`
  and `visemes`). Then `/health` must show their names instead of `stand-in`. If either pulls in
  a large dependency, that is a download to ask the user about.
- **The web app.** It needs the Studio's address (`http://127.0.0.1:8100`) from its own
  configuration; the Studio already allows the origins `http://localhost:3000` and
  `http://127.0.0.1:3000`. Show `origin` on every performance; show the attribution when it is
  not `null`; show the credit meter from `/v1/credits` only on the laptop; send `allow_live`
  only from an explicit action by the presenter.
- **Demo packs.** Copy `var/performances/<id>/` folders as they are and write the `index.json`
  the contract describes. The Studio does not write `index.json`.
- **Library audio.** Set `STUDIO_LIBRARY_AUDIO_DIR` (section 2).
- **Before any live call**, with the team: open `GET /v1/credits` with live mode on. That is the
  first contact with ElevenLabs; it reads the subscription and converts nothing. The first
  conversion should be one 15-second excerpt, checked against section 11 below.

## 11. What is assumed, and what only a real call can settle

- **The error body.** The two error-reference pages returned HTTP 403 to the fetch tool, so the
  general error shape (`{"detail": {"status", "message"}}`) is an assumption. The provider does
  not rely on it: it searches the whole body for the documented identifiers
  (`copyrighted_material_detected`, quota and plan wording) and the tests feed it several shapes.
  An unrecognised error is treated as a failure and, with `auto`, falls through to `local-dsp`.
- **The cost.** 1,200 credits per minute is a documented figure, not a measurement.
- **Free-plan limits** on the API (output format, whether a key can carry a credit limit, whether
  designed voices work with the Voice Changer on Free) are as the roadmap records them:
  documented or unverified, never tried.
- **Sound quality** of the local timbre change and of the realignment has been checked by
  numbers in tests, not by listening.

## 12. What only the team can do

1. Create the ElevenLabs Free account, with no card on file. One person holds it.
2. Set the data-use opt-out in the account's settings.
3. Create an API key restricted to what the Studio uses (the Voice Changer and reading the
   subscription), with a credit limit if the Free plan offers one.
4. Put the key in `services/studio/.env` on the presentation laptop. Never in a chat, a commit,
   a screenshot or a shell variable.
5. Design the voices from the briefs in `voice.json` (three slots for four personas: roadmap
   section 8, decision 4) and paste each `voice_id` into its file.
6. Approve every action that spends credits: voice design, each batch of the demo pack, and
   switching `STUDIO_ELEVENLABS_LIVE` and `STUDIO_PRESENTATION` on.
7. Decide the open points of roadmap section 8: presentation date, account holder, Arabic
   recordings, which three personas get voices, avatar style, landing Phase 1.
8. Decide whether the 46 unverified library licences may be used (section 6).
9. Approve or refuse the PyTorch and Demucs download for real vocal separation (section 5).
