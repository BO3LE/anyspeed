# ElevenLabs runbook: from a new key to Rashed singing live

For the owner of the ElevenLabs account, on the day the key exists. Every step that can spend
credits is a dry run first and only spends after you type `--yes` (or `yes` at the prompt). The
whole run below is planned at **about 350 credits** (400 by the Studio's cautious estimate) out of
the Free plan's 10,000 a month.

Background, the rule about keys and what to do if a key leaks: `services/studio/ELEVENLABS_SETUP.md`.
Nothing here has been run against the real service yet; everything was tested against the fake
server in `services/studio/tests/fake_elevenlabs.py`.

In a terminal, a command without `--yes` shows its plan and then asks; anything but `yes` stops it
with nothing spent. Without a terminal (a script, a pipe) it only shows the plan.

Commands run from `services/studio`. `PY` is `.venv/Scripts/python` on Windows (Git Bash) and
`.venv/bin/python` on macOS and Linux.

## 0. Before the key

- The account is on the **Free** plan, with **no payment card** saved and Auto Top Up off
  (`ELEVENLABS_SETUP.md`, section 1). The Studio refuses to spend on any other kind of account.
- "Improve the models for everyone" is switched off (`ELEVENLABS_SETUP.md`, section 2).

## 1. Create a restricted key

ElevenLabs website, **Developers → API Keys → Create API key** (`https://elevenlabs.io/app/developers/api-keys`).

| Setting | Choose |
|---|---|
| Name | `anyspeed-studio-laptop` |
| Restrict key | **on**: never "all" |
| Speech to Speech (`speech_to_speech`) | on: the Voice Changer conversion |
| User (`user_read`) | read: plan and balance, which the Studio must see before it spends |
| Voices (`voices_read`) | read: `studio.account` lists the voices |
| Voice Generation (`voice_generation`) | on: only for the voice design (step 4) |
| Voices (`voices_write`) | write: only to save the chosen preview as a voice (step 4) |
| Everything else (Text to Speech, User write, Dubbing and the rest) | off |
| Credit quota (`character_limit`) | `8500` if the page offers it: requests that cost credits fail once the key has used that much in a month |
| IP allowlist | empty |
| Expire after | 30 days if the presentation is within a month |

Which endpoint needs which permission is **not stated** in the documentation: the names above
are the closest match. If a call answers `the API key lacks a permission this call needs (HTTP 403, insufficient_permissions)`,
add that one permission and note here which it was. When Rashed's voice is saved (step 4), you
can make a narrower key with only `speech_to_speech`, `user_read` and `voices_read`, put it into
`.env` and delete the first one.

The key is shown once. Copy it straight into the file of step 2, nowhere else: not a chat, a
terminal command, a ticket or a screenshot.

## 2. Put it into `services/studio/.env`

```bash
cd services/studio
cp .env.example .env          # only if .env does not exist yet
git check-ignore -v .env      # must print services/studio/.gitignore; if it prints nothing, stop
```

Open `.env` **in an editor** and fill in:

```
STUDIO_ELEVENLABS_BASE_URL=https://api.elevenlabs.io
ELEVENLABS_API_KEY=<paste here, in the editor>
```

Leave `STUDIO_ELEVENLABS_LIVE=0`. The scripts below switch live on for their own run only, and
the service only when started with `--live` (step 7).

The key is read from this file only (a key exported in the shell is ignored). It is held in an
object that prints as `Secret(set)`, sent only as the `xi-api-key` header to `https://*.elevenlabs.io`
or a test server on this machine, and never written to output, logs, HTTP answers, errors,
performance files or the ledger: `tests/test_key_redaction.py` checks all of these.

## 3. Check the account (free)

```bash
$PY -m studio.account
```

GET requests only. Expect:

```
ACCOUNT   plan: free   credits used: 0 of 10000   left: 10000
          Free plan with no paid billing: the Studio may use it.
VOICES    0 in the account
PERSONAS  rashed   no voice id yet  ...
```

If the plan is not `free`, or it says the account shows billing, **stop** and tell the project owner.

## 4. Design Rashed's voice (about 100 credits)

The description and the preview text are in `personas/rashed/voice.json` under
`providers.elevenlabs.voice_design`: an original Gulf tarab baritone described by its timbre
only (deep, warm, chest resonance, husky edge, gentle vibrato, Gulf Arabic accent). It names no
singer and must never be steered towards one.

**Dry run** (reads the balance, sends nothing that costs):

```bash
$PY -m studio.voice_design design --persona rashed
```

```
  endpoint      POST /v1/text-to-voice/design   model eleven_multilingual_ttv_v2   output mp3_44100_128
  preview text  100 characters
  estimate      100 credits for one generation of three previews (charged by the preview text's characters)
  balance       plan free, 10000 of 10000 credits left, voice slots 0/3
Dry run: nothing was spent. Run again with --yes to spend it.
```

**Spend** (one generation, never retried; the true cost is the balance after minus before and
goes into the ledger with purpose `voice-design`):

```bash
$PY -m studio.voice_design design --persona rashed --yes
```

The three previews are saved in `var/voice-design/rashed/<time>/preview-1.mp3` … `preview-3.mp3`,
with `design.json` (model, the `request-id` and `character-cost` headers, credits charged).
Listen to them. If none fits, one more attempt is another 100 credits: run the same command again.

**Save the chosen preview** (0 credits; it takes one of the Free plan's 3 custom voice slots).
Dry run, then for real:

```bash
$PY -m studio.voice_design save --persona rashed --preview 2
$PY -m studio.voice_design save --persona rashed --preview 2 --yes
```

This writes the new `voice_id` into `personas/rashed/voice.json` (and the design's date and
request id into `voice_design`). A voice id is not a secret, so that file is committed as usual.
Run `$PY -m studio.account` again: `rashed   <id> (in the account)`.

## 5. Get a clean vocal

ElevenLabs converts a voice, not a whole song, and the Studio never sends a whole mix. Either:

- **a library song**: install the separation environment once (`docs/SETUP.md`, section 2:
  Demucs, about 0.9 GB, free; ask the owner before downloading), or
- **the team's own unaccompanied recording**: hand it over with `POST /v1/uploads` (see
  `ELEVENLABS_SETUP.md`, section 7, step 4) and use `--upload-id`.

## 6. The first 15-second singing conversion (about 250 credits; the Studio estimates 300)

Without `--track` the script picks a song the licence check allows to be changed, measured in
`studio/singing.json` as sung all through its best 15 seconds, preferring a public-domain
dedication. Today that is **020086 "Young Men Lodgers", Alice Lloyd, CC0 1.0** (sung 100 %, 96 % of
the energy in the voice), 5 s to 20 s.

**Dry run:**

```bash
$PY -m studio.trial --persona rashed
```

```
  source        track 020086 "Young Men Lodgers" by Alice Lloyd; licence CC0 1.0 Universal (...); sung 100%, voice share 96%
  excerpt       5 s to 20 s
  voice         <id>, model eleven_voice_changer_v2, mode singing
  separation    ready
  estimate      300 credits (Studio planning rate 1200/min); 250 at the documented 1000/min
  balance       plan free, 9900 of 10000 credits left; Studio spent 100 this period (cap 8500, reserve 1800)
Dry run: nothing was spent. Run again with --yes to convert.
```

**Convert:**

```bash
$PY -m studio.trial --persona rashed --yes
```

It goes through every gate of a Stage request: a Free account, the ledger's monthly cap and live
reserve, a clean vocal with singing in it, the cache, one call with no retry. The request is
`POST /v1/voice-changer/{voice_id}?output_format=mp3_44100_128` with `model_id=eleven_voice_changer_v2`,
`voice_changer_mode=singing`, `seed=0`. Afterwards it prints the performance folder, the credits
estimated and charged, and suggests a `STUDIO_CREDITS_PER_MINUTE` if the measured rate differs.

If ElevenLabs refuses the audio as copyrighted (HTTP 400, `copyrighted_material_detected`), use
the team's own recording instead. Whether a refused call is charged is not documented; the
ledger records whatever the balance shows.

## 7. Check where the voice came from

`var/performances/<id>/performance.json` carries a `provenance` object; the Stage shows its `label`:

| `provenance.label` | Meaning |
|---|---|
| `elevenlabs-live` | converted by ElevenLabs in this request |
| `elevenlabs-cached` | an earlier ElevenLabs conversion of exactly this vocal, voice, model, mode and seed, served from the cache (0 credits) |
| `local-dsp` | the Studio's own free timbre change; not ElevenLabs |
| `mock` | development data, including anything from the local test server (`simulated: true`) |

After step 6 expect `"label": "elevenlabs-live"`, `"provider": "elevenlabs"`, `"model": "eleven_voice_changer_v2"`,
`"mode": "singing"`, Rashed's `voice_id`, `generated_at`, and ElevenLabs' `request_id` and
`character_cost`. Running step 6 again gives `elevenlabs-cached` with the same `request_id` and
spends nothing. The ledger has one row per paid call:

```bash
sqlite3 -header -column var/ledger.sqlite3 "SELECT id, purpose, credits_estimated, credits_charged, status FROM calls WHERE account='elevenlabs';"
```

## 8. The Stage with live conversion

From the repository root:

```bash
bash scripts/stage-demo.sh --live
```

It starts the Studio with live on and presentation mode (the 1,800-credit reserve open) for this
run only. Each conversion still needs its tick-box and confirmation on the page, and the step-6
excerpt now plays from the cache for free. Ctrl+C stops everything and live is off again.

## Expected credits

| Step | Credits | Basis |
|---|---|---|
| 3. account check, every balance read, dry runs | 0 | GET requests generate nothing |
| 4. one voice design (three previews) | 100 | charged by the preview text's characters; ours has 100 |
| 4. saving the preview as a voice | 0 | costs a voice slot (Free: 3), not credits |
| 6. one 15-second singing conversion | 250 (Studio reserves 300) | 1,000 credits a minute on the pricing page; the Studio plans with 1,200 |
| 6 again, or the same excerpt on the Stage | 0 | served from the cache |
| **Total** | **about 350** (at most 400 by the Studio's estimates) | of 10,000 a month |

## Sources (read 20 December 2026)

- Voice Changer models and singing mode: <https://elevenlabs.io/docs/overview/capabilities/voice-changer>
  (`eleven_voice_changer_v2` is the newest model, for speech and singing; `voice_changer_mode`
  `singing` "keeps the sung key and uses the singing model"; without `model_id` the deprecated
  English model is used; 5 minutes per segment; copyright refusals are HTTP 400 `copyrighted_material_detected`).
- Voice Changer endpoint: <https://elevenlabs.io/docs/api-reference/speech-to-speech/convert>
  (`POST /v1/voice-changer/{voice_id}`, multipart `audio`, `model_id`, `voice_changer_mode`
  (v2 only), `seed`, `pitch_shift_semitones`, `remove_background_noise`; default output `mp3_44100_128`).
- Response headers `request-id` and `character-cost`: <https://elevenlabs.io/docs/api-reference/introduction>.
- Prices: <https://elevenlabs.io/pricing> (Free: 10,000 credits a month; Voice Changer 1,000
  credits a minute; Voice Design included) and <https://elevenlabs.io/pricing/api> (Voice Changer
  $0.12 a minute; Voice Library voices not usable through the API on Free).
- Voice slots: <https://elevenlabs.io/docs/overview/administration/billing> ("The free plan offers
  three custom voice slots that you can use to create voices with our Voice Design tool").
- Voice Design cost: <https://elevenlabs.io/docs/help-center/product/voices/voice-design/how-much-does-voice-design-cost.md>
  (credits only when generating; charged by the preview text's characters).
- Voice Design API: <https://elevenlabs.io/docs/api-reference/text-to-voice/design> (preview text
  100 to 1,000 characters; default model `eleven_multilingual_ttv_v2`; three previews with
  `generated_voice_id`) and <https://elevenlabs.io/docs/api-reference/text-to-voice/create>
  (`voice_name`, `voice_description`, `generated_voice_id` → `voice_id`).
- Key permissions and credit quota: <https://elevenlabs.io/docs/api-reference/service-accounts/api-keys/create>
  and <https://elevenlabs.io/docs/api-reference/authentication>. Neither maps permissions to endpoints.

Not documented, to be settled by the first real run: the permission each endpoint needs, the
credits per character of Voice Design with each design model, how a 15-second excerpt is rounded,
and whether a refused call is charged.
