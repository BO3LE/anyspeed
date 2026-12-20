# Setting up ElevenLabs for the Studio

For the team member who will hold the ElevenLabs account. It assumes you have never used
ElevenLabs. It covers the account, the API key, the voices, the first live call, the credit
ledger and changing a key.

**State on 20 December 2026.** There is no account and no key. No code, test or script of this
project has ever contacted ElevenLabs, and the Studio runs without any of this (it then sings
with its free local voice). Nothing below has been tried on a real account.

**Where the facts come from.** ElevenLabs' public documentation, help centre and pricing page,
read on 19 and 20 December 2026 through a page reader (section 12 lists the pages). Labels on
the website may differ from what is written here. Where the documentation does not say
something, this guide says **unverified** instead of guessing.

## The rule about keys

> A key is never pasted into a chat, a ticket, a commit or a log, and a key that has been
> exposed anywhere is revoked and replaced before any use.

"A chat" includes a conversation with an AI assistant. The same goes for a screenshot, a screen
share, an e-mail and a command typed into a terminal (the shell keeps a history). If you are not
sure whether a key was exposed, treat it as exposed: section 10 says what to do.

## What costs credits, and who approves it

Creating the account, the key and the settings costs nothing. Two things cost credits: designing
a voice on the ElevenLabs website (section 5) and converting a vocal through the Studio
(section 7). **Each of them needs the project owner's approval first**, every time: a voice
design session, the first test call, each batch of the demo pack, and presentation mode. Until
then `STUDIO_ELEVENLABS_LIVE` stays `0` (section 6).

## 1. The account: Free plan, no payment card

1. One person creates the account at `elevenlabs.io` and keeps its password (in a password
   manager, not in the project). ElevenLabs' terms allow one free account per user and forbid
   sharing credentials (roadmap, section 3.1), so the team does not make a second one.
2. Confirm the plan is **Free**. The pricing page gives the Free plan 10,000 credits a month.
3. Confirm that **no payment method is saved** on the account, and keep it that way:
   - do not add a card;
   - do not buy "Pay As You Go" credits (they are prepaid, and the documentation says a card
     has to be added first);
   - check that "Auto Top Up" is off, and leave it off (the documentation says it charges a
     saved card; it does not say whether it starts switched off).

   Where the payment settings sit in the website's menus was not recorded: look in the
   account's subscription or billing page.

What is and is not established: the Pay As You Go page (read again on 20 December 2026) says
that it is prepaid, with no postpaid billing or debt, and that a payment method has to be added
before a first top-up. That an account with no card on file therefore cannot be charged is an
inference, and the roadmap (section 3.1) marks it as one: the page does not say so outright. The
Studio does not rely on it. Before
every paid call it reads the account and refuses live conversion unless the tier is `free`, no
credit-limit extension is set, there are no open invoices, no overage is shown and the account
is not disabled (`Subscription.billing_refusal` in `studio/providers/elevenlabs.py`).

## 2. Switch off the use of your data for training

Do this before any recording is uploaded. In the app: profile icon → **Terms and privacy** →
**Data use** → switch off **"Improve the models for everyone"** → **"Update your choice"**.
The help centre says this is open to every plan and applies to data sent after the change.
(The stricter "zero retention" mode is for enterprise customers only.)

Upload only recordings the team has the rights to: the terms require it (roadmap, section 3.1).

## 3. Create a restricted API key

Where: the **API Keys** page (`https://elevenlabs.io/app/developers/api-keys`), also reached
from **MCP and API** in the sidebar, tab **API Keys**.

Give the key a name that says where it is used. Then restrict it. The documentation names three
restrictions and an expiry:

| Setting | What to choose | Why |
|---|---|---|
| Scope (which endpoints the key may use) | Only what the Studio calls: the Voice Changer and reading the account. In the API's own names: `speech_to_speech` and `user_read`. Nothing else. | See below: this minimum is **unverified**. |
| Credit limit ("credit quota") | `8500` if the page offers it. | It is the Studio's own monthly cap (`STUDIO_MONTH_CAP`), so the key becomes the third independent stop of the contract. **Unverified:** whether a Free account is offered this, and when the limit resets. |
| IP allowlist | Leave empty. | A laptop changes networks; a request from an address not on the list is refused with HTTP 403. |
| "Expire After" | The default is **Never**; presets run from 15 minutes to 30 days. If the presentation is less than 30 days away, a 30-day expiry is a reasonable extra stop. | An expired key is refused with HTTP 401; the Studio then says the key was not accepted and sings with the local voice. |

**The minimum permissions are unverified.** The Studio makes exactly two calls:
`GET /v1/user/subscription` (reads the plan and the balance) and
`POST /v1/voice-changer/{voice_id}` (converts a vocal). ElevenLabs' documentation lists the
permission names a key can carry (`speech_to_speech`, `user_read`, `text_to_speech`,
`voices_read`, `voices_write`, `user_write`, `models_read`, `voice_generation`,
`speech_history_read`, `audio_isolation` and others) but does not say which permission each
endpoint needs. `speech_to_speech` and `user_read` are the closest match by name, and
third-party examples that could not be checked say the same. How the website labels them was not
recorded either. So:

- start with those two and nothing else; never choose unrestricted access;
- if that is not enough, the Studio says so in plain words:
  `the API key lacks a permission this call needs (HTTP 403, insufficient_permissions); see ELEVENLABS_SETUP.md`.
  Add **one** permission, try again, and write down here which one was needed;
- never add `user_write` or text to speech. The voices can be designed on the website by the
  account holder (section 5), which needs no extra permission. To design them through the API
  instead, with `python -m studio.voice_design`, the key also needs `voice_generation` and
  `voices_write`: see [`docs/ELEVENLABS_RUNBOOK.md`](../../docs/ELEVENLABS_RUNBOOK.md), which is the
  step-by-step for the first real session (key, account check, voice design, the first 15-second
  conversion with `python -m studio.trial`, and checking the result's `provenance`).

Two more things the documentation says:

- the key is shown in full only once, when it is created. Copy it straight into the file of
  section 4 and nowhere else;
- creating a personal key "requires a Full Seat". What that means for a one-person Free account
  is not stated. If the page will not let you create a key, stop and report it.

## 4. Put the key into `services/studio/.env`, yourself

Nobody else does this step for you, and no assistant or script writes this file.

```bash
cd services/studio
cp .env.example .env
chmod 600 .env
git check-ignore -v .env
```

The last command must print a line that names `services/studio/.gitignore`. If it prints
nothing, stop: the file would not be ignored by git.

Now open `.env` in a text editor and fill in two lines by hand:

```
STUDIO_ELEVENLABS_BASE_URL=https://api.elevenlabs.io
ELEVENLABS_API_KEY=            ← paste the key here, in the editor
```

Leave `STUDIO_ELEVENLABS_LIVE=0` as it is.

Do not:

- write the key with a shell command (`echo …`, `printf …`): the command, with the key in it,
  stays in the shell's history;
- `export` the key in a shell. It would not even work: the Studio reads the key from this file
  only and ignores a key in the environment;
- put it in `.env.example`, which is committed;
- print the file (`cat .env`) while a screen is shared or recorded, or take a screenshot of it.

With the key and the address in place and live still `0`, nothing can be sent anywhere:
`GET /health` reports `"live": false` with the reason
`live conversion is off (STUDIO_ELEVENLABS_LIVE is not 1)`. Whether the key itself works is first
seen in section 7.

## 5. Design the voices (costs credits; needs approval)

Voices are designed on the ElevenLabs website (Voice Design), by hand. The Studio and the key
take no part in it, so the Studio's ledger does not record this spending; the account's balance
does, and the Studio reads that balance before every call.

For each persona the brief is in `personas/<id>/voice.json`, under
`providers.elevenlabs.voice_design`:

| Field | Goes into | Limits (documentation) | Ours |
|---|---|---|---|
| `prompt` | the voice description | 20 to 1,000 characters | 348, 314, 267 and 246 characters (Rashed, Layan, Zayn, Nova) |
| `preview_text` | the text the previews speak | 100 to 1,000 characters | exactly 100 each, the least the service takes |

- **Cost.** One generation returns three previews and is charged once, by the number of
  characters in the preview text: **100 credits** with our texts. The roadmap (section 5.5)
  plans three personas × up to two attempts = about 600 credits.
- **Check before you start:**

  ```bash
  .venv/bin/python -m studio personas
  ```

  It prints what one attempt costs for each persona and anything wrong with the two texts.
- **Slots.** A Free account has 3 custom voice slots and 55 voice add or edit operations a
  month. There are four personas, so the team has to choose three (roadmap, section 8,
  decision 4). Saving a preview as a voice takes one slot.
- **Original voices only.** The personas are fictional characters. Do not name, describe or
  steer a voice towards any real singer or speaker. Each brief says so in its `notes`.
- **Judge it later.** A designed voice can sound different singing than in its spoken preview.
  The real test is a converted excerpt (section 7), not the preview.
- **After saving:** in **My Voices**, open the voice's **More actions** menu and choose
  **Copy voice ID**. Paste the id into that persona's `voice.json` as
  `providers.elevenlabs.voice_id` (replacing `null`) and note it in `voice_design.status`.
  A voice id is an identifier, not a credential: on its own it gives no access to the account,
  so it lives in this committed file. Until an id is there, that persona cannot be converted
  live whatever the switches say.

Not usable: voices from the public Voice Library (the documentation says they are not available
through the API on Free), and the old default voices (roadmap, section 3.1).
**Unverified:** that a designed voice works as the Voice Changer's output voice on the Free plan
specifically. The documentation says designed voices can be used; it does not mention the plan.

## 6. What stays off until the project owner approves

`STUDIO_ELEVENLABS_LIVE=0` stays in `.env`. With it, no request can reach ElevenLabs: not a
conversion and not even the free read of the balance. Do not change this line in the file; the
approved session of section 7 switches live on for one run only.

`STUDIO_PRESENTATION` also stays `0`. It opens the 1,800-credit reserve and is for the
presentation itself.

## 7. The first live session (only after approval)

1. **Start the Studio with live on for this run only.** A setting in the environment wins over
   the file, so the file keeps saying `0`:

   ```bash
   STUDIO_ELEVENLABS_LIVE=1 .venv/bin/python -m studio
   ```

   When this process stops, live is off again.

2. **Read the account.** In a second terminal:

   ```bash
   curl -s http://127.0.0.1:8100/v1/credits
   ```

   This is the project's first contact with ElevenLabs. It reads the subscription and converts
   nothing. Expect `"source":"account"`, `"live":true`, `"tier":"free"`, `"limit":10000` and
   the numbers `used`, `remaining` and `resets_at`.
   - `"source"` is still `"ledger"`: the account could not be read. The reason is in the
     Studio's own terminal, on a line starting `the ElevenLabs account could not be read:`
     (section 11 explains each reason).
   - `"live":false` although a tier is shown: `GET /health` gives the reason under
     `providers.elevenlabs.reason` (for example a tier that is not `free`). Stop and report it.
     Do not work around it.

3. **Ask for an estimate.** It spends nothing:

   ```bash
   curl -s -X POST http://127.0.0.1:8100/v1/estimate -H 'Content-Type: application/json' -d '{"persona_id":"rashed","provider":"elevenlabs","duration_s":5}'
   ```

   Expect `"credits":100` and `"allowed":true`. If `allowed` is `false`, `reason` says why.

4. **The first conversion: five seconds of the team's own unaccompanied recording.** Not a
   library song (ElevenLabs checks uploads for copyrighted music and may refuse them)
   and not the built-in test tone (it would spend credits on a synthetic sound). Hand the
   recording over, then ask for the performance with the `upload_id` from the first answer:

   ```bash
   curl -s -X POST http://127.0.0.1:8100/v1/uploads -F 'file=@take1.wav' --form-string 'license=Our own recording; all rights held by the team'
   ```

   ```bash
   curl -s -X POST http://127.0.0.1:8100/v1/performances -H 'Content-Type: application/json' -d '{"persona_id":"rashed","source":{"kind":"recording","upload_id":"PASTE_UPLOAD_ID"},"provider":"elevenlabs","allow_live":true,"duration_s":5}'
   ```

   The answer carries the job's `id`. Read the result:

   ```bash
   curl -s http://127.0.0.1:8100/v1/performances/PASTE_JOB_ID
   ```

   In the performance, `origin` must be `live`, and `credits_estimated` and `credits_charged`
   show the planned and the measured cost. If they differ, set `STUDIO_CREDITS_PER_MINUTE` to
   the measured rate so that later estimates are right.

5. **Stop the Studio** (Ctrl-C). Live is off again.

Asking for the same excerpt, persona and seed again costs nothing: it is served from the cache
with `origin` `cached`, and it works with live off.

## 8. What each first action costs

| Action | Credits | Basis |
|---|---|---|
| Account, data-use setting, API key | 0 | nothing is generated |
| `GET /v1/credits` with live on (reads the subscription) | 0 expected | it generates nothing; the answer's `used` would show any change |
| `POST /v1/estimate` | 0 | it reads the balance and converts nothing |
| One voice-design generation (three previews) | 100 | the documentation charges the preview text's characters; ours have 100 |
| Voice design as planned (3 personas × up to 2 attempts) | about 600 | roadmap, section 5.5 |
| First test conversion, 5 seconds | 100 estimated | the Studio plans with 1,200 credits a minute; the pricing page says 1,000 a minute for the Voice Changer, which would be about 83 |
| One 15-second preview | 300 estimated | same rates; 250 at the pricing page's figure |
| The same request again | 0 | served from the cache; nothing is sent |
| A call that fails | **unverified** | whether ElevenLabs charges a failed call is not documented. The Studio reads the balance after every call, failed or not, and records whatever was taken |

The true cost of a conversion is not known until the first one is made: how ElevenLabs rounds a
short excerpt is not documented either. That is why the first call is five seconds.

The Studio's limits with the shipped settings (`STUDIO_MONTH_CAP=8500`,
`STUDIO_LIVE_RESERVE=1800`), all checked before a call is sent:

- an ordinary call is refused if it would take the Studio's spending in the billing period above
  6,700 credits, or leave the account with fewer than 1,800;
- in presentation mode a call may use the reserve, up to 8,500;
- no call may be estimated at more than the account has left.

## 9. Reading the ledger and the remaining credits

**Quick look**, at any time:

```bash
curl -s http://127.0.0.1:8100/v1/credits
```

| Field | Meaning |
|---|---|
| `source` | `ledger`: live is off or the account could not be read, so the account fields are `null`. `account`: the numbers were just read from ElevenLabs. `mock`: a local test server |
| `tier`, `limit`, `used`, `remaining`, `resets_at` | the account's plan, its credits for the period, how many are used and left, and when the period ends |
| `ledger.month_spent` | credits spent **through the Studio** in the account's current billing period |
| `ledger.month_cap`, `ledger.live_reserve` | the two limits of section 8 |
| `ledger.presentation` | `true` when the server was started with `STUDIO_PRESENTATION=1` |

`remaining` is the account's truth and includes what voice design used on the website.
`month_spent` only knows the Studio's own calls.

**Every call**, one row each (the file is `services/studio/var/ledger.sqlite3`):

```bash
sqlite3 -header -column var/ledger.sqlite3 "SELECT id, created_at, persona_id, seconds, credits_estimated, credits_charged, balance_before, balance_after, presentation, status, error FROM calls WHERE account = 'elevenlabs' ORDER BY id;"
```

- `credits_charged` is measured: the balance after the call minus the balance before it. It is
  empty when the balance could not be read afterwards; such a row counts at `credits_estimated`.
- `status` is `started`, `ok` or `failed`. A row is written before the call is sent, so a crash
  in the middle of a call can only make the ledger stricter.
- rows with `account = 'simulated'` come from the local test server and are not real credits.

**What was refused, fell back to the local voice or came from the cache:**

```bash
sqlite3 -header -column var/ledger.sqlite3 "SELECT created_at, kind, detail FROM events ORDER BY id DESC LIMIT 20;"
```

Each finished performance also carries its own `credits_estimated`, `credits_charged` and
`origin` in `performance.json`. The usage page on the ElevenLabs website is the second source;
if it and the ledger disagree, stop converting and find out why.

## 10. Changing (rotating) a key

Change the key after the presentation, when the person holding the laptop changes, and at once
if it may have been exposed.

**Planned change:**

1. On the API Keys page, create a new key with the same restrictions (section 3).
2. Open `.env` in the editor and replace the old value with the new one, yourself.
3. Restart the Studio. It reads its settings when it starts.
4. In an approved live session, check that `GET /v1/credits` answers with
   `"source":"account"`.
5. Delete the old key on the API Keys page.

Nothing else changes. The cache and the ledger do not depend on the key, so everything already
converted is still served without a call.

**The key was exposed, or might have been** (pasted into a chat, a ticket or a log; visible in a
screenshot or a screen share; typed into a shell; committed; on a lost laptop):

1. **Delete the old key on the API Keys page first**, before anything else. Do not use it again,
   not even to check something.
2. Look at the account's usage for calls you did not make, and at the plan and the payment
   settings (section 1).
3. Then follow the planned change from step 1.

If a key was committed, deleting the commit is not enough: the key is revoked all the same. The
documentation says ElevenLabs disables a key it finds in a public GitHub repository; do not
count on that.

## 11. If something goes wrong

The Studio's messages are its own words: they name the HTTP status and ElevenLabs' identifier
and never repeat the text ElevenLabs sent. A request with `provider: "auto"` and `allow_live`
is still performed, with the local voice, and the message appears in its `warnings`; a request
with `provider: "elevenlabs"` fails with the message.

| The Studio says | Meaning | What to do |
|---|---|---|
| `live conversion is off (STUDIO_ELEVENLABS_LIVE is not 1)` | The normal state. | Nothing. |
| `no API key in services/studio/.env` | Live is on and the file has no key. | Section 4. |
| `no base URL is configured (STUDIO_ELEVENLABS_BASE_URL)` | The address line is empty. | Section 4. |
| `the base URL is neither a local test server nor an https host under elevenlabs.io` | A typing mistake in the address. Nothing was sent, so the key did not leave the machine. | Correct the address. |
| `ElevenLabs did not accept the API key (HTTP 401, …)` | The key is mistyped, expired or deleted. | Check the key's row on the API Keys page; if in doubt, rotate (section 10). |
| `the API key lacks a permission this call needs (HTTP 403, insufficient_permissions)` | The key's scope is too narrow. | Add one permission (section 3) and note which. |
| `ElevenLabs refused the call for this key or account (HTTP 403, …)` | For example a request from an address that is not on the key's allowlist. | Check the key's restrictions. |
| `the account's tier is '…', not 'free'`, `… a credit-limit extension …`, `… open invoices`, `… an overage` | Money is or could be involved. The Studio refuses live conversion. | Stop. Tell the project owner. Do not change Studio settings to get past it. |
| `ElevenLabs has disabled free-tier use for this account or network: unusual activity` | ElevenLabs' own block. | Stop and report. Do not make another account. |
| `ElevenLabs refused the audio as copyrighted material` | The copyright check matched the upload. | Use the team's own recording. |
| `ElevenLabs refused the call: the account's credits are used up` | The month's credits are gone. | Wait for `resets_at`. Do not buy credits. |
| `ElevenLabs is busy or limiting requests (…); the call was not repeated` | Rate limit; the documentation gives the Free plan two requests at a time. | Wait, then ask again by hand. The Studio never repeats a paid call on its own. |
| `ElevenLabs does not know this voice, model or endpoint (HTTP 404, …)` | A wrong or deleted voice id, most likely. | Compare `voice_id` in `voice.json` with My Voices. |
| `no ElevenLabs voice has been designed for this persona yet (voice_id is null)` | Section 5 is not done for this persona. | Design the voice, or use another persona. |
| `the monthly cap is …`, `… are reserved for the presentation`, `the account has … credits left …` | The ledger refused the call before sending it. | Section 8. Raising a limit is the project owner's decision. |
| `Nothing was sent to ElevenLabs: …` | The excerpt is a song that was not separated, has almost no singing, or is almost silent. | Choose another excerpt; credits are not spent on these. |

What the Studio does with the key, so that it can be checked in the code:

- it is read from `services/studio/.env` only (`studio/config.py`) and held in an object whose
  printed form is `Secret(set)`;
- it is sent only as the `xi-api-key` header, only to a server on this machine or, while live is
  on, to an `https` host under `elevenlabs.io`; anything else is refused before a connection is
  opened; redirects are not followed and no proxy settings are picked up;
- `tests/test_elevenlabs_failures.py` runs 67 failure cases against a local fake server and
  checks in each that neither the key nor ElevenLabs' text reaches a response or a file.

## 12. Open points and sources

**Unverified, to be settled by the first approved session:**

1. which permissions the two calls need (section 3);
2. whether a Free account can set a credit limit on a key, and when it resets;
3. whether a designed voice works with the Voice Changer on the Free plan;
4. the real cost of a conversion, how short excerpts are rounded, and whether a failed call is
   charged;
5. whether a Free account without a card can be charged at all (inferred from the Pay As You
   Go page, not stated there), and whether Auto Top Up starts switched off;
6. the website's exact labels for the permissions and for the payment settings.

**Pages read** (public, no account; 19 and 20 December 2026). `D` stands for
`https://elevenlabs.io/docs`, `H` for `D/help-center`.

| Topic | Page |
|---|---|
| Keys: where, restrictions, expiry, rotation, disabling | `D/overview/administration/workspaces/api-keys`, `D/api-reference/authentication`, `H/technical/how-do-i-authorize-myself-using-an-api-key` |
| Permission names | `D/api-reference/service-accounts/api-keys/create` |
| Errors | `D/eleven-api/resources/errors`, `H/technical/api-error-code-400-or-401`, `H/technical/api-error-code-429`, `H/technical/api-error-code-422` |
| Voice Changer | `D/overview/capabilities/voice-changer`, `D/changelog/2026/10/26` |
| Voice Design and slots | `D/overview/capabilities/voices`, `D/api-reference/text-to-voice/design`, `D/creative-platform/voices/voice-design`, `H/product/voices/voice-design/how-much-does-voice-design-cost`, `D/overview/administration/billing` |
| Data use | `H/legal/is-my-data-used-to-improve-eleven-labs-ai-models`, `D/eleven-api/resources/zero-retention-mode` |
| Plan, prices, billing | `https://elevenlabs.io/pricing`, `D/overview/administration/pay-as-you-go` |
| Publishing on the Free plan | `H/legal/can-i-publish-the-content-i-generate-on-the-platform` |

Two pages could not be read (HTTP 403): `D/api-reference/errors` and
`D/developer-guides/error-messages`.

The Free plan is for non-commercial use, and published output has to carry "elevenlabs.io" or
"11.ai" in its title. The Studio writes `Voice conversion: elevenlabs.io` into every performance
made with ElevenLabs; showing it is the website's job (`docs/STUDIO.md`, "For Phase 6").
