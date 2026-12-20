# AnySpeed — singing personas and maqam: roadmap and architecture assessment

Written 19 December 2026, before any implementation. Nothing in this document
has been built yet, and no ElevenLabs credit has been spent.

Every claim below is marked by where it comes from:

- **measured** — run on this machine during the assessment (scratch copy, not the repo);
- **documented** — stated in an official source, linked;
- **unverified** — the sources do not say; the roadmap names the test that settles it.

## 1. What is being built

Four original, fictional singing personas. Each has its own 3D avatar and its
own AI voice. A visitor picks a song excerpt, a persona and (optionally) an
Arabic maqam; the persona appears to sing it.

| Persona | Style | Voice brief |
|---|---|---|
| Rashed | Traditional Gulf tarab | deep, warm male |
| Layan | Emotional Arabic tarab | soft female |
| Zayn | Modern pop | youthful, energetic male |
| Nova | R&B | smooth, expressive female |

Fixed constraints:

- ElevenLabs is mandatory (course requirement) and does the singing voice conversion.
- Zero cost: ElevenLabs Free plan only, no card on file, no paid features.
- No ElevenLabs credit is spent without explicit approval for that action.
- No imitation of any real person's voice or likeness.
- Everything except the voice conversion runs locally with free tools.
- The provider and the persona list must be replaceable without touching the rest.

## 2. Verdict in short

| Question | Answer |
|---|---|
| Can the Free plan do singing voice conversion by API? | Yes, as documented; one small approved test call must confirm it (the v2 model is five days old). |
| How much does the Free plan buy? | About 33–40 fifteen-second conversions a month. |
| Are there free stock voices to assign to personas? | Not reliably. The default voices expire on 31 December 2026. Designed voices are the dependable route, and Free has only 3 voice slots. |
| Is anything better than ElevenLabs for Arabic singing? | Nothing demonstrably. No comparison exists for Arabic singing, for any tool. |
| Can a maqam be applied to a vocal for free? | Yes for the vocal. Not for a full harmonic backing track; that part is rearranged, not retuned. |
| Can the pitch-shift weakness in PR 2 be fixed without retraining? | Yes. A scratch test raised correct answers from 47% to 99% (measured, 60 tracks). |
| Biggest risks | ElevenLabs' copyright check on sung uploads; Arabic singing quality (undocumented); avatar creation effort; credit budget against the presentation date. |

## 3. Verified facts the design rests on

### 3.1 ElevenLabs Free plan

| Fact | Status | Source |
|---|---|---|
| Endpoint is `POST /v1/voice-changer/{voice_id}`; the old `/v1/speech-to-speech/...` path is deprecated | documented | [API reference](https://elevenlabs.io/docs/api-reference/speech-to-speech/convert), [changelog 26 Oct 2026](https://elevenlabs.io/docs/changelog/2026/10/26) |
| `eleven_voice_changer_v2` converts singing to singing; `voice_changer_mode="singing"`; `pitch_shift_semitones` −24..24; released 14 Dec 2026 | documented | [capability page](https://elevenlabs.io/docs/overview/capabilities/voice-changer), [changelog](https://elevenlabs.io/docs/changelog/2026/12/14) |
| Omitting `model_id` falls back to a deprecated English model, so it must always be set | documented | [models](https://elevenlabs.io/docs/overview/models) |
| Free plan may call the API; no plan gate is documented for v2 | documented, gate unverified | [help centre](https://elevenlabs.io/docs/help-center/technical/how-much-does-it-cost-to-use-the-api) |
| Input must be a clean vocal without accompaniment; up to 5 min, under 50 MB | documented | capability page |
| Falsetto and some dynamics are not fully captured; "generate a few takes" | documented | capability page |
| Uploads are checked for copyrighted music; a match returns 400 with the status `copyrighted_material_detected` | documented (re-read 20 Dec 2026) | capability page |
| The output keeps the input's language; accent controls do nothing in singing mode | documented | capability page |
| Arabic singing quality | **unverified** | not documented anywhere |
| Free plan: 10,000 credits a month, no rollover | documented | [pricing](https://elevenlabs.io/pricing) |
| Voice Changer costs 1,000 credits per minute (site) or 8.3 included minutes (API page, about 1,200 per minute) | documented, inconsistent | [pricing](https://elevenlabs.io/pricing), [API pricing](https://elevenlabs.io/pricing/api) |
| Billing granularity (per second, rounding, charge on failed calls) | **unverified** | — |
| Free output is limited to `mp3_44100_128` | documented | API reference |
| `seed` is best effort; determinism is not guaranteed | documented | API reference |
| Free concurrency: 2 requests | documented (table has no Voice Changer column) | [429 help page](https://elevenlabs.io/docs/help-center/technical/api-error-code-429) |
| Pay-as-you-go is prepaid, with no postpaid billing or debt; a payment method has to be added before a first top-up; Auto Top Up is a switch the account holder turns on | documented (re-read 20 Dec 2026) | [pay as you go](https://elevenlabs.io/docs/overview/administration/pay-as-you-go) |
| A Free account with no card on file therefore has no way to be charged | **inferred** from the row above; the page does not say so outright, and does not say Auto Top Up is off by default | — |
| `GET /v1/user/subscription` returns `character_count`, `character_limit`, `next_character_count_reset_unix` | documented | [API reference](https://elevenlabs.io/docs/api-reference/user/subscription/get) |
| API keys can be restricted to chosen features and given a credit limit | documented; availability on Free unverified | [API keys](https://elevenlabs.io/docs/overview/administration/workspaces/api-keys) |
| Voice Library voices cannot be used through the API on Free (402 `paid_plan_required`) | documented | [voices](https://elevenlabs.io/docs/overview/capabilities/voices) |
| Default voices expire 31 Dec 2026 and exist only on accounts created before March 2026 | documented | [default voices](https://elevenlabs.io/docs/help-center/product/voices/my-voices/what-are-default-voices) |
| Voice Design is open to all users; a design call costs the characters of its preview text (100–1,000) and returns 3 previews | documented | [Voice Design cost](https://elevenlabs.io/docs/help-center/product/voices/voice-design/how-much-does-voice-design-cost) |
| A designed voice can be the Voice Changer output voice | documented (not stated for Free specifically) | capability page |
| Free has 3 custom voice slots; instant voice cloning is not on Free | documented | [voice slots](https://elevenlabs.io/docs/help-center/account/general/how-many-voice-slots-do-i-get-per-tier-and-how-can-i-increase-it) |
| Free is non-commercial; published output must carry "elevenlabs.io" or "11.ai" in its title | documented | [publishing](https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform) |
| One free account per user and IP; no credential sharing | documented | [terms](https://elevenlabs.io/terms-of-use), [accounts](https://elevenlabs.io/docs/help-center/account/general/can-users-have-more-than-one-account) |
| Uploads need all necessary rights; uploads train models unless opted out | documented | [terms](https://elevenlabs.io/terms-of-use), [data use](https://elevenlabs.io/docs/help-center/legal/is-my-data-used-to-improve-eleven-labs-ai-models) |
| Stem separation and Music API are paid-only | documented | [music](https://elevenlabs.io/docs/overview/capabilities/music) |

Consequences:

- **Voices.** Do not build on the default voices. Each persona gets a designed
  voice. With 3 slots and 4 personas, at most three personas can be converted
  live at any one time; the fourth is served from cache until a slot is swapped.
  A zero-credit call to `GET /v2/voices` on the real account will show whether
  any pre-made voice is also available.
- **Budget.** Plan on 300 credits per 15-second conversion (33 a month) until
  the first approved call measures the real cost.
- **Songs.** The copyright check may reject real songs even when their licence
  allows the use. The team's own a-cappella recordings are the safe input.
- **Later.** If the personas become a product, the Free plan's non-commercial
  rule and title attribution no longer fit; that would need a paid plan.

### 3.2 This project and this machine

| Fact | Status |
|---|---|
| Apple M4 Pro, 48 GB RAM, 453 GB free; `ffmpeg`, `sox`, `rubberband` and Blender are installed | measured |
| The `anyspeed` conda env has librosa and soundfile but no PyTorch, Demucs or pyworld | measured |
| No ElevenLabs key or configuration exists in the project | measured |
| 241 of the 500 library songs are No-Derivatives licensed and may not be modified | measured |
| About 213 allow modified versions (151 BY-NC-SA, 23 BY-NC, 17 BY-SA, 16 BY, 6 CC0/public domain); 44 are public domain with a sound-recording caveat | measured |
| The library has no Arabic or Middle Eastern genre among its 59 genres | measured |
| PR 1's commit is an ancestor of PR 2, and its three avatar files are byte-identical in PR 2 | measured |
| PR 2 builds; web 58/58 and API 69/69 tests pass | measured |
| Ready Player Me shut its services on 31 January 2026, which is why the avatar URL is dead | documented ([TechCrunch](https://techcrunch.com/2025/12/19/netflix-acquires-gaming-avatar-maker-ready-player-me/)) |

### 3.3 Pitch-shift recognition (measured, 60 tracks, 10-second clips)

PR 2's own evaluation script, run on 60 tracks:

| Pitch shift | PeakNetFP top-1, as PR 2 stands | With resampling hypotheses |
|---|---|---|
| 0 st | 100% | 100% |
| ±1 st | 100% | 98–100% |
| ±3 st | 5–15% | 95–100% |
| ±6 st | 2–7% | 100% |
| All cells | 47.1% | 99.1% |

The fix does not touch the model. A pitch shift at unchanged tempo equals a
resample plus a time-stretch. Resampling the query back by 2^(−k/12) restores
the pitch and leaves only a tempo change of 0.71×–1.41×, which PeakNetFP is
built to survive. The API tries k = 0, ±2, ±4, ±6 and keeps the best score.

Not yet known: the effect on false matches for unknown songs (taking the best
of seven attempts raises the chance of a false match, so the thresholds must be
recalibrated), results at 5-second clips, and latency on Vercel. In the test,
all seven attempts with both engines took about 1.3 s per query while eight
jobs ran in parallel.

## 4. Alternatives to ElevenLabs

No tool, free or paid, publishes results for Arabic singing. The only numbers
for singing conversion are Seed-VC's own, on Chinese data, where zero-shot
Seed-VC and per-voice RVC are close
([EVAL.md](https://raw.githubusercontent.com/Plachtaa/seed-vc/main/EVAL.md)).

| Option | Licence (code / weights) | Needs training per voice | Fit here |
|---|---|---|---|
| ElevenLabs Voice Changer v2 | proprietary | no | Required. Primary provider. |
| Seed-VC (singing model) | GPL-3.0 / GPL-3.0; archived Nov 2025 | no, 1–30 s reference | Best zero-shot local candidate; runs on Apple Silicon; keep it outside the repo as a separate tool. |
| SoulX-Singer-SVC | Apache-2.0 (code and weights) | no | Most permissive; Mac support unverified. |
| RVC / Applio | MIT | yes, 10+ min of audio and a training run | Too heavy per persona. |
| Amphion Vevo2, YingMusic-SVC | weights non-commercial (CC BY-NC-ND / CC BY-NC) | no | Usable for a course demo only. |
| Kits.ai free plan | hosted | — | 15 conversion minutes but 0 download minutes: not usable. |
| ACE Studio, Synthesizer V | commercial | — | No Arabic. |

Assessment: ElevenLabs stays the primary converter, as required. The provider
interface (section 5.2) makes Seed-VC a drop-in second provider if the Phase 3
listening test shows ElevenLabs is weak on Arabic melisma. A local converter
needs a legitimately licensed target voice; whether ElevenLabs output may be
used as that reference is unresolved in its terms, so it will not be.

## 5. Architecture

### 5.1 Where things run

```mermaid
flowchart LR
  subgraph laptop["Presenter's laptop (local only)"]
    studio["Studio service (new, Python)\nseparate · pitch · maqam · mix · visemes\ncache · credit ledger"]
    cache[("Local cache\ncontent-addressed")]
    studio --- cache
  end
  eleven["ElevenLabs API\nVoice Changer v2"]
  studio -- "vocal stem only,\nwhen approved + within budget" --> eleven

  subgraph public["Public (Vercel)"]
    web["Website\nStage page · avatars"]
    api["Recognition API\n(unchanged, stays light)"]
    blob[("Blob store\ndemo pack")]
  end
  studio -- "publish demo pack" --> blob
  web -- "pre-generated performances" --> blob
  web -- "/engine/*" --> api
  web -. "live mode, only when the\nStudio service is reachable" .-> studio
```

- **Studio service** is new: a local FastAPI service in `services/studio/` with
  its own conda env (`anyspeed-studio`: PyTorch, Demucs, pyworld). It is never
  deployed. `services/api` stays NumPy-only, as CLAUDE.md requires.
- **The public site has no ElevenLabs key.** It plays a pre-generated demo
  pack. Live conversion exists only on the presenter's laptop, so no visitor
  can spend credits.
- **The ElevenLabs key** lives in `services/studio/.env` (git-ignored), is
  restricted to the features used, and carries a credit limit if the Free plan
  allows one.

### 5.2 Modules and the seams between them

| Module | Job | First implementation | Swappable for |
|---|---|---|---|
| `separate` | song → vocal + drums + bass + other | Demucs `htdemucs` (PyPI 4.1.0) | demucs-mlx, RoFormer models |
| `f0` | vocal → pitch curve | RMVPE | SwiftF0 (onnxruntime only) |
| `voice` | vocal + persona → converted vocal | `ElevenLabsProvider` | `LocalDspProvider`, `SeedVcProvider` |
| `maqam` | vocal + pitch curve + maqam → retuned vocal | pyworld (WORLD vocoder) | Rubber Band `--pitchmap` |
| `mix` | vocal + stems (+ drone) → preview | NumPy + pyloudnorm | — |
| `visemes` | vocal → mouth-shape track (JSON) | vowel/energy classifier | wav2vec2 phones, forced alignment |
| `ledger` | cache, credit accounting, limits | SQLite + files | — |

Provider interface, the only thing the rest of the system knows about a voice engine:

```python
class VoiceProvider(Protocol):
    name: str                      # "elevenlabs" | "local-dsp" | "seed-vc"
    def available(self) -> bool: ...
    def estimate_credits(self, seconds: float) -> int: ...        # 0 for local providers
    def convert(self, vocal: Path, persona: Persona, *, seed: int) -> Conversion: ...
```

A persona is data, not code: `personas/<id>/persona.json` holds name, style,
avatar file, colours, expression preset, and one voice entry per provider.
Adding a persona means adding a folder.

### 5.3 Pipeline order and why

1. Cut the 15-second excerpt.
2. Separate (local, free).
3. Convert the vocal with the persona's voice (ElevenLabs: the only step that costs credits).
4. Extract pitch from the converted vocal (local).
5. Apply the maqam, if any (local).
6. Remix with the arrangement the maqam allows (local).
7. Compute the viseme track from the final vocal (local).

Converting **before** the maqam step means one paid conversion per
(excerpt, persona) serves all five maqamat for free. The alternative order,
retune first and let ElevenLabs carry the quarter-tones, is tested once in
Phase 3 because it would avoid a second resynthesis.

### 5.4 Credit safety

| Rule | Mechanism |
|---|---|
| 15-second previews by default | Studio rejects longer input unless a flag is set per request |
| Cache everything, never regenerate | Key = SHA-256 of (vocal audio, provider, model, voice id, mode, seed, parameters); a hit never calls the API |
| Pre-generated demo samples | The demo pack is built from the cache and published to the Blob store |
| Live requests during the presentation | Allowed only on the laptop, drawn from a reserved part of the budget |
| Show remaining credits and estimates | `GET /v1/user/subscription` before and after each call; the difference is the true cost |
| Strict usage limit | Three independent stops: the key's credit limit, the ledger's monthly cap and live reserve, and a dry-run default (`STUDIO_ELEVENLABS_LIVE=0`) |
| No paid billing | No card on the account; the service refuses to start if the subscription tier is not `free` or if `max_credit_limit_extension` is above 0 |
| Local fallback | On quota, copyright or network errors the request falls through to `LocalDspProvider` |
| Honest labels | Every result carries `origin`: `live` (ElevenLabs, just now), `cached` (ElevenLabs, earlier), or `local` (no ElevenLabs); the page shows it as a badge |

`LocalDspProvider` is a WORLD-vocoder timbre change (pitch range and formant
shift per persona). It is not voice conversion and the badge says so.

### 5.5 Budget plan (10,000 credits a month, 300 per conversion assumed)

| Use | Calls | Credits |
|---|---|---|
| First test call (5 s) to measure the real cost | 1 | ~100 |
| Voice design, 3 personas × up to 2 attempts × 100 characters | 6 | ~600 |
| Phase 3 proof of concept: 2 personas × (2 Arabic + 2 English) + 2 order tests | 10 | ~3,000 |
| Demo pack: remaining persona × excerpt pairs | 12 | ~3,600 |
| Live reserve for the presentation | 6 | ~1,800 |
| Unallocated | | ~900 |

This fits one month only if nothing is repeated. Credits do not roll over, so
the work is best spread across two billing cycles, with the demo pack finished
before the presentation month.

## 6. Roadmap

Effort is in working days for one person and is an estimate. Every phase costs
$0. Each phase ends with its acceptance criteria checked and reported.

### Phase 1 — Make PR 2 mergeable; retire PR 1

**Work**

- Create a branch in `BO3LE/anyspeed` from PR 2's head, keeping the colleague's commits, and open one new PR.
- Avatar: remove the dead remote model URL; hide the card until a local model exists (Phase 4 supplies it).
- API: report `pitch_st` only for a matched result.
- Home demo: remove the typed pitch cut-offs; drive the sketch from measured data after Phase 2, or show no pitch states.
- Commit the generated `pitch_profiles.npz` (5.5 MB) so the API reports pitch; the evaluation matrix follows in Phase 2.
- Lip-sync audio path: stop routing playback through Web Audio (final design in Phase 4).
- Benchmark script: shift pitch at the source sample rate, then resample to 8 kHz, as the browser does.
- Update the docs that still say pitch is out of scope (`STATUS.md`, `SYSTEM_DESIGN.md`, `PRESENTATION.md`).
- Close PR 1 and PR 2 with a note pointing to the new PR.

**Requirements:** the uncommitted docs and `presentation/` on local `main` are committed or set aside first, so the branch starts clean.

**Limitations:** the singer card is hidden, not finished, at the end of this phase.

**Risks:** the Vercel checks on fork PRs need deploy authorisation; a branch inside the main repo avoids that.

**Acceptance**

- Web tests, type-check, lint and build pass; API tests pass; the TensorFlow parity test still passes.
- `/speed-lab` shows no error card and logs no console error.
- An unmatched result shows no pitch or speed estimate.
- No typed performance claim remains on the home page.
- PR 1's commit is confirmed an ancestor of the new branch, then PR 1 and PR 2 are closed.

**Effort:** 1–2 days.

### Phase 2 — Pitch-robust recognition and a full, measured evaluation

**Work**

- Change `docs/API_CONTRACT.md` first: describe the hypothesis search and any new debug fields.
- Implement the resampling hypotheses in `services/api` (NumPy only), with an early exit when hypothesis 0 already matches.
- Report pitch as k plus the residual from the existing estimator; correct the reported speed by the resampling factor.
- Recalibrate the decision thresholds in `pipeline/evaluate.py` for the best-of-seven rule, on unknown songs, to the same 1% false-acceptance target.
- Run the 500-track speed × pitch evaluation; write `evaluation_matrix.json`; regenerate `docs/RESULTS.md` with `make_results_md.py`.
- Re-run the paper's speed-only evaluation to show it has not regressed.
- Classic stays as published: it is the baseline that breaks.

**Requirements:** local library audio (present); SoX and librosa (present).

**Limitations**

- Shifts are covered to ±7 semitones; beyond that recognition fails by design.
- Latency rises for shifted clips (up to seven model passes).
- The speed × pitch test uses the library tracks as queries, unlike the paper's separate test set; the page must say so.

**Cost:** $0. The full grid is an overnight run (about 15 hours estimated from the 60-track timing); a reduced grid (3 clip lengths, 1 excerpt per track) is 3–4 hours.

**Risks:** more false matches until thresholds are recalibrated; latency on Vercel's CPU; the API function's time limit.

**Acceptance**

- Top-1 at ±3 and ±6 semitones, 10-second clips, 500 tracks: at least 90% (target; the 60-track result was 95–100%).
- Unknown-song acceptance stays at about 1% after recalibration.
- Speed-only results match the current `eval.json` within one percentage point.
- p95 API latency under 2 s locally for a 10-second clip.
- Every number on the Evaluation page and home page traces to `eval.json` or `evaluation_matrix.json`.

**Effort:** 2–3 days plus the overnight run.

### Phase 3 — Proof of concept: ElevenLabs Voice Changer, two personas

**Step 0, zero credits (needs your account and a go-ahead):** read the
subscription and voice list. This shows the tier, the balance, the reset date,
the slots, and whether any pre-made voice is usable.

**Work**

- Studio service skeleton: `separate`, `voice` (ElevenLabs + local DSP), `ledger`, cache.
- Design voices for two personas (suggested: Rashed and Nova, the two furthest apart).
- One 5-second test conversion to measure the real credit cost and confirm Free access to v2.
- Convert 2 Arabic and 2 English excerpts per persona.
- Measure and report: melody preservation (pitch correlation between input and output), separation quality, latency, credits per call.
- Structured listening test by the team (intelligibility, naturalness, persona fit, artefacts), Arabic and English separately.
- One order test: maqam before conversion against maqam after.
- Optional, zero credits: the same excerpts through Seed-VC for comparison.

**Requirements**

- An ElevenLabs Free account created by one team member, no card, data-use opt-out set, and a restricted key.
- **Authorised audio.** English: library tracks with a licence that allows modified versions. Arabic: the library has none, so the team records short a-cappella takes (which also skips separation and avoids the copyright check) or supplies recordings it has the rights to.
- A new conda env with PyTorch and Demucs (about 3 GB of downloads).

**Limitations**

- 128 kbps MP3 output on Free.
- Falsetto and some dynamics are documented as weak.
- The documented guidance is to generate several takes; the budget allows one.
- Separation leaves reverb and backing-vocal residue that the converter may sing.

**Cost:** $0; about 3,700 of the month's 10,000 credits.

**Risks**

- Free access to v2 turns out to be gated (the test call settles it; the fallback is the deprecated multilingual model while it remains).
- The copyright check rejects library songs.
- Arabic consonants and melisma degrade.
- The designed voice sounds different when singing than in its spoken preview.

**Acceptance**

- A written results table: per excerpt, credits, latency, pitch correlation and listening scores.
- Melody preserved: pitch correlation of at least 0.9 on every excerpt.
- Ledger total equals the account's balance change exactly.
- A repeated identical request makes no API call.
- A go/no-go decision on ElevenLabs quality for Arabic, and on the maqam order.

**Effort:** 3–4 days.

### Phase 4 — 3D personas: avatars, lip-sync, expressions, switching

**Work**

- Create four original characters with MPFB2 in Blender (CC0 assets; Oculus viseme and ARKit shape keys), exported as self-hosted GLB.
- Compress with glTF-Transform (meshopt, 1024-pixel textures) to a few megabytes each.
- Lip-sync from a precomputed viseme track per performance, played against `audio.currentTime`. No Web Audio on the playback path.
- Expression layer from pitch, loudness and note onsets, with a preset per persona; visemes own the mouth, expressions own brows, eyes and head.
- One canvas, preloaded models, render only while visible and playing; reduced-motion support.
- Self-hosted lighting instead of the CDN preset.
- Add the new libraries and assets to `NOTICE.md` and the About page.

**Requirements:** Blender (installed); the Stage page design follows `docs/DESIGN_BRIEF.md`.

**Limitations**

- No tool publishes lip-sync accuracy for sung audio; quality is judged by eye on Arabic and English clips.
- Realistic Gulf attire (thobe, ghutra, abaya) has no ready-made free asset and must be modelled.
- MPFB characters are realistic-generic, not stylised; a consistent art direction takes iteration.

**Cost:** $0.

**Risks:** avatar creation is the part most dependent on hands-on art work, estimated at 1–2 days for the first persona; if attire stalls, VRoid (stylised, VRM format) is the fallback. iOS Safari can kill texture-heavy WebGL pages without warning.

**Acceptance**

- Four distinct avatars, none resembling a real person, each under 5 MB.
- Mouth closes on silence and opens on sustained vowels within 80 ms of the audio, checked on six clips.
- Persona switch under 500 ms after preload on a laptop.
- Sound and animation work on Safari (macOS) and on an iPhone.
- The canvas stops rendering when off-screen.

**Effort:** 6–9 days, mostly avatar creation.

### Phase 5 — Maqam transformation engine

**Work**

- Research note with the interval table used, its sources, and its limits.
- Tonic and mode detection of the source vocal (pitch histogram plus a key template).
- Degree mapping from the source scale to the target maqam, note by note, keeping vibrato and ornaments as deviations around the new note centre.
- Resynthesis with WORLD, formants preserved.
- Interval tables as data, with a regional "flavour" offset; no hard-coded 50-cent steps.
- Arrangement per maqam (below), a synthesised tonic-and-fifth drone, loudness-matched mixing.
- A pitch-histogram check that the output's note centres land on the target degrees.

| Maqam | Nominal degrees (cents from tonic) | Fits a 12-tone backing? | Arrangement |
|---|---|---|---|
| Nahawand | 0 200 300 500 700 800 1100 | Yes, over a minor key | Full backing |
| Hijaz | 0 100 400 500 700 800 1000 | Mostly; practice narrows the augmented second | Full backing or reduced, by ear |
| Rast | 0 200 350 500 700 900 1050 | No: neutral 3rd and 7th | Drums, bass, drone; harmony stem muted |
| Bayati | 0 150 300 500 700 800 1000 | No: neutral 2nd | Drums, bass, drone; harmony stem muted |
| Saba | 0 150 300 400 700 800 1000 | No | Drums, bass, drone; harmony stem muted |

Performed intonation differs from these nominal values and varies by region
and decade. In Sami Abu Shumays's tuning presets Rast's third lies at 342–356
cents (nominal 350), Bayati's second at 138–143 and Saba's at 136 (nominal 150)
([Abu Shumays, Ableton maqam guide](https://tuning.ableton.com/arabic-maqam/maqam-guide)
and its preset pages). Across the presets the engine uses, the difference from
the table above is under 10 cents for most degrees and reaches 25; the
comparison and other reported figures are in `docs/MAQAM_ENGINE.md` §2.3,
written in Phase 5. [MaqamWorld](https://www.maqamworld.com/en/maqam.php) is the
source for the scales' structure; it gives no tuning figures.

**Limitations (stated on the page)**

- The result is a melody recoloured to a maqam's intervals. A maqam is also a melodic path, characteristic phrases and modulations, which this does not create.
- A full harmonic backing cannot be retuned to quarter-tones for free; the credible tools are all paid.
- Each resynthesis adds some vocoder colour to the voice.
- No published research on maqam retuning of vocals was found; this is original work for the project.

**Cost:** $0, and no credits: it runs on already-converted vocals.

**Risks:** wrong tonic detection moves every note to the wrong place; fast melisma is hard to segment; the bass stem may still clash on altered degrees.

**Acceptance**

- For each of the five maqamat on four test vocals: at least 80% of note centres within 15 cents of the target degree.
- Formants preserved: no audible "chipmunk" effect on ±150-cent moves.
- Tonic detection correct on the test set, with a manual override in the interface.
- A listening check by someone who knows the maqamat, recorded in the research note.

**Effort:** 6–8 days.

### Phase 6 — Experience, performance, mobile, Safari

**Work**

- Stage page: persona picker, maqam picker, player, avatar, origin badge, credit meter (laptop only), licence and "elevenlabs.io" attribution on each performance.
- Demo pack published to the Blob store with a manifest; the public site works with no Studio service.
- Lazy-load the 3D code and models only when the Stage is opened.
- Safari and iOS: playback started inside the tap; `navigator.audioSession.type = "playback"` so the mute switch does not silence it.
- Accessibility: keyboard operation, reduced motion, text alternatives for the avatar.
- Update the contract, system design, status, README, the slide deck source, and the AI log.

**Limitations:** live conversion is laptop-only by design; low-end phones may get a static avatar image.

**Cost:** $0.

**Risks:** iOS memory limits; Blob store transfer limits on Vercel's free tier.

**Acceptance**

- The Stage works on Chrome, Firefox, Safari (macOS) and iOS Safari, with sound.
- The 3D bundle is not downloaded on any other page.
- First performance playable within 3 s on a laptop connection.
- Every performance shows its origin badge, its song licence and the ElevenLabs attribution.
- A rehearsal of the live demo with the network off falls back to cached and local results without an error.

**Effort:** 4–5 days.

## 7. Risks across phases

| Risk | Likelihood | Effect | Response |
|---|---|---|---|
| ElevenLabs rejects song vocals as copyrighted | medium | no live conversion of library songs | team a-cappella recordings; cached results; local fallback |
| Arabic singing quality is poor | unknown | weak Arabic demo | Phase 3 decides early; Seed-VC as a second provider |
| Free-plan rules change (v2 is days old, default voices are being retired) | medium | calls fail | provider behind an interface; step 0 checks the live account; everything already generated stays in the cache |
| Credits run out before the presentation | medium | no live demo | reserved live budget; demo pack finished a cycle earlier |
| Avatar creation overruns | high | fewer personas with avatars | start with two; VRoid fallback |
| Derivative works of No-Derivatives songs | certain if unchecked | licence breach | Studio only accepts tracks whose licence allows changes; 241 tracks are excluded |
| Account flagged for "unusual activity" on a shared network | low | Free tier disabled | one account, one person, no VPN, no shared credentials |

## 8. Decisions needed before Phase 3

1. **Presentation date** — sets which billing cycles the credits come from.
2. **ElevenLabs account** — who creates and holds it (one person; I do not create accounts or handle its password).
3. **Arabic recordings** — who records the a-cappella takes, or which recordings the team has rights to.
4. **Three slots, four personas** — which three get live voices first.
5. **Avatar style** — realistic (MPFB) or stylised (VRoid).
6. **Landing Phase 1** — approval to push a branch, open the new PR and close PR 1 and PR 2.
