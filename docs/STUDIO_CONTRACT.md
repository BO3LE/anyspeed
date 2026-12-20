# Persona studio — shared contract

The source of truth between the parts of the singing-persona work that are built in parallel:
the Studio service (Phase 3), the avatars (Phase 4) and the maqam engine (Phase 5). The plan
behind it is [`PERSONA_ROADMAP.md`](PERSONA_ROADMAP.md). The recognition API keeps its own
contract, [`API_CONTRACT.md`](API_CONTRACT.md), and is not touched by any of this.

Two mirrors follow this document and nothing else:

- Python: `packages/contracts/anyspeed_contracts/` (standard library only, with tests);
- TypeScript: `apps/web/src/lib/stage/contract.ts`.

**Change control.** These three, the roadmap and `personas/*/persona.json` are frozen while the
phases run in parallel. If your part needs a change, do not edit them: write the request under
"Contract change requests" in your own document and say so in your report. The coordinator
changes the document and both mirrors together.

**Version 1.1** (20 December 2026) only adds to 1.0: everything written for 1.0 still reads,
validates and type-checks the same. The six changes were requested by Phase 3 (`docs/STUDIO.md`,
"Contract change requests"):

1. a persona id is a lower-case slug and the name of its folder, so a new character is a new
   folder (section 3); the four built-in ids are unchanged;
2. optional `warnings` on `Performance` and `StudioJob` (sections 3 and 5);
3. optional `source`, `start_s`, `seed`, `allow_live` and `allow_long` on an estimate request
   (section 5);
4. the error code `internal_error` (section 5);
5. a signature for the maqam drone (section 4);
6. presentation mode is a server-side switch, reported read-only in the credits (section 6).

**Version 1.2** (20 December 2026) only adds to 1.1: everything written for 1.0 or 1.1 still
reads and validates. It lets the Stage page offer the song library itself and play the original
against a performance:

1. `GET /v1/tracks` lists the library tracks a persona may sing, and
   `GET /v1/tracks/{id}/audio` serves the preview of a listed track (section 5);
2. optional `original_url` on `Performance`: the unchanged excerpt the performance was made from
   (section 3), served like the performance's other files and copied into a demo pack.

**Version 1.3** (20 December 2026) only adds to 1.2: everything written for 1.0 to 1.2 still
reads and validates. It lets the person at the Stage choose the maqam's tonic by name when the
engine is unsure of it:

1. optional `tonic_note` on `StudioPerformanceRequest`, one of `TONIC_NOTES` (section 5);
2. `TONIC_NOTES` and, in Python, `tonic_note_hz(name, octave=3)` in both mirrors.

Both mirrors carry `CONTRACT_VERSION`. A phase picks a new version up by merging the local
branch `persona/shared-contracts` into its own branch; nothing in 1.1 forces it to do so early.

## 1. How the phases depend on each other

| Phase | Needs | From | Until then |
|---|---|---|---|
| 2 Recognition | nothing from 3–5 | — | runs on its own |
| 3 Studio | live conversion, voice design, the listening test, the maqam-order test | an ElevenLabs account, a key and an approval per credit-spending action, all from the team | mock provider and local DSP; the live provider is written but stays off |
| 3 Studio | the maqam stage | Phase 5 (`maqam.retune`) | a stand-in behind the same signature (returns the vocal unchanged, with a warning) |
| 3 Studio | the viseme stage | Phase 4 (`visemes.analyse`) | a stand-in behind the same signature (open/close from loudness) |
| 3 Studio | vocal separation | PyTorch and Demucs: a download of about 0.9 GB (measured in Phase 3: an 810 MB environment and 86 MB of weights) and heavy computing | a pass-through separator that treats the input as a clean vocal |
| 4 Avatars | performances to play | Phase 3 (`performance.json`) | sample performances it makes itself, labelled `mock` |
| 4 Avatars | the expression cues | pitch, loudness and note starts | its own analyser (`packages/visemes`) |
| 5 Maqam | vocals to retune | Phase 3's converted vocals; the team's Arabic recordings | synthesised test vocals whose notes are known |
| 5 Maqam | backing arrangement and mixing | Phase 3 (`mix`, separated stems) | the engine returns the retuned vocal and, on request, a drone; mixing is Phase 6 |
| 6 Integration | everything above | Phases 2–5 | not started: it wires the real parts together, adds the Stage to the site's navigation and updates the shared documents |

Nothing in Phases 3, 4 and 5 needs another of them to finish first, as long as each codes
against the structures and signatures below.

## 2. Conventions

- Times in seconds, pitch in Hz, intervals in cents (1200 per octave), levels 0..1.
- A vocal between stages is mono float32 in −1..1 at 44,100 Hz (`VOCAL_SAMPLE_RATE`). A stage
  given another rate resamples at its own edge.
- A preview is at most 15 s (`MAX_PREVIEW_SECONDS`).
- JSON files carry a `schema` tag (`anyspeed.<thing>/1`). A reader refuses a tag it does not know.
- Personas: `rashed`, `layan`, `zayn`, `nova`. Original, fictional characters; no real person's
  name, voice, face or likeness anywhere: assets, prompts, file names, documents.
- Maqamat: `nahawand`, `hijaz`, `rast`, `bayati`, `saba`.
- Visemes: the Oculus set `sil PP FF TH DD kk CH SS nn RR aa E I O U`. A model's morph targets
  are named `viseme_<id>`; blinking uses the ARKit names `eyeBlinkLeft`, `eyeBlinkRight`.
- **Origin** of a voice: `live` (ElevenLabs, just now), `cached` (ElevenLabs, earlier), `local`
  (no ElevenLabs), `mock` (development data). `live` and `cached` always mean the provider is
  `elevenlabs`; nothing else may use them. The page shows the origin as a badge and never
  presents `local` or `mock` as a real voice conversion.
- Providers: `elevenlabs`, `local-dsp`, `seed-vc`, `mock`.

## 3. Data structures

Field-by-field definitions are in the two mirrors; this section says what each one is for.

| Structure | File | Made by | Read by |
|---|---|---|---|
| `Persona` | `personas/<id>/persona.json` | coordinator | everyone |
| persona voice | `personas/<id>/voice.json` | Phase 3 | Studio only |
| persona avatar | `personas/<id>/avatar.json` | Phase 4 | Stage page; Studio passes it through |
| `PitchTrack` | `pitch.json` | maqam engine (`extract_pitch`) | Studio, viseme analyser |
| `Note` | inside results | maqam engine | Studio, reports |
| `MaqamSpec` | data inside `packages/maqam` | Phase 5 | Studio (`GET /v1/maqamat`), Stage page |
| `MaqamResult` | Python only | maqam engine | Studio |
| `VisemeTrack` | `visemes.json` | viseme analyser | Stage page |
| `ExpressionTrack` | `expression.json` | viseme analyser | Stage page |
| `Conversion` | Python only | a voice provider | Studio |
| `Performance` | `performance.json` | Studio, or Phase 4's samples | Stage page |
| `PerformanceIndex` | `index.json` | whoever publishes a folder of performances | Stage page |

Rules that the mirrors enforce:

- A persona id is a lower-case slug, `[a-z][a-z0-9-]{1,31}` (2 to 32 characters, starting with a
  letter), and is the name of its folder under `personas/`. Adding a character is adding a
  folder, with no change to the contract or to code. `PERSONA_IDS` lists the four built-in
  characters only; list personas from the data (`GET /v1/personas`, a pack's manifests), not
  from that constant.
- `PitchTrack.f0_hz[i]` is the pitch at `i * hop_s`; `0` means unvoiced.
- `Note.cents` is the note's centre relative to the tonic, not folded into one octave.
- `MaqamSpec.degrees_cents` starts at 0, rises, and stays below 1200. Interval tables are data
  with a named `flavour`; no hard-coded 50-cent steps. `backing` is `full` or `reduced` (drums,
  bass and a drone; the harmony stem is muted).
- `VisemeTrack.cues` are in rising time order and the first is at 0. A cue holds until the next;
  the player blends between them. Lip-sync is driven by this track against `audio.currentTime`,
  with no Web Audio on the playback path.
- `ExpressionTrack.pitch` is the melody relative to the clip's median, in octaves clipped to
  −1..1, `null` where unvoiced.
- `Performance.*_url` are relative to the manifest's own location unless absolute, so the same
  manifest works from the Studio, a public folder or a demo pack. A folder of performances is
  `index.json` plus one folder per performance holding `performance.json` and its files.
- `Performance.warnings` (optional) says in plain words what could not be done as asked: a step
  that was skipped, a fall-back that was taken. It is left out of the JSON when there is nothing
  to say, so a 1.0 manifest and a quiet 1.1 manifest are identical.
- `Performance.original_url` (since 1.2, `string | null`, null when absent) names the unchanged
  excerpt of the source: the whole mix before separation, with the same start and length as the
  performance, in the same audio format (`original.mp3` or `original.wav`). It follows the rule
  for every `*_url`. The Studio writes it for every kind of source; a manifest written before 1.2
  has none and still loads. It is the licensed source itself, so it is shown with the source's
  title and licence, never as a persona's work.
- A performance whose provider is `elevenlabs` carries the attribution
  `Voice conversion: elevenlabs.io`. A `Source` always states its licence; a library track with a
  No-Derivatives licence is never a source.

The two persona files that are not frozen are owned by their phase, which documents their
shape: `voice.json` (`anyspeed.persona.voice/1`: one entry per provider; the ElevenLabs entry
has `voice_id: null` until the team's account has designed the voice) and `avatar.json`
(`anyspeed.persona.avatar/1`: model path, poster image, colours, expression preset). Fixed here:
a persona's model is `apps/web/public/models/personas/<id>.glb`, served as
`/models/personas/<id>.glb`, under 5 MB.

## 4. Stage signatures (Python)

Each stage is a plain function or object with one of these shapes. The Studio calls them and
knows nothing else about their insides. `vocal` is a NumPy float32 mono array.

```python
# packages/maqam — Phase 5
maqam.list_maqamat(flavour: str = "nominal") -> list[MaqamSpec]
maqam.extract_pitch(vocal, sample_rate: int, *, hop_s: float = 0.01) -> PitchTrack
maqam.detect_tonic(pitch: PitchTrack) -> tuple[float, str]            # tonic in Hz, source mode
maqam.segment_notes(pitch: PitchTrack, *, tonic_hz: float | None = None) -> list[Note]
maqam.retune(vocal, sample_rate: int, maqam_id: str, *, tonic_hz: float | None = None,
             flavour: str = "nominal", pitch: PitchTrack | None = None) -> MaqamResult
maqam.drone(tonic_hz: float, duration_s: float, sample_rate: int, *, maqam: MaqamSpec | None = None,
            level: float = 0.2) -> ndarray                            # float32 mono, peaking at `level`

# packages/visemes — Phase 4
visemes.analyse(vocal, sample_rate: int, *, pitch: PitchTrack | None = None) -> tuple[VisemeTrack, ExpressionTrack]

# services/studio — Phase 3
class VoiceProvider(Protocol):                                        # in anyspeed_contracts
    name: str
    def available(self) -> bool: ...
    def estimate_credits(self, seconds: float) -> int: ...            # 0 for local and mock providers
    def convert(self, vocal_path: str, persona: Persona, *, seed: int) -> Conversion: ...

studio.separate.Separator.separate(mix, sample_rate: int) -> dict[str, ndarray]   # vocals, drums, bass, other
```

`retune` must return audio of the input's length (within one frame) at the input's rate, keep
vibrato and ornaments as deviations around the new note centre, preserve formants, and report
`within_15_cents`. A wrong or missing tonic is the caller's to override with `tonic_hz`.

`drone` returns a tonic-and-fifth drone of `duration_s` at `sample_rate`, on its own; with
`maqam` given the fifth follows that maqam's own fifth degree. The Studio's mix stage takes it as
an optional array and uses it for a maqam whose `backing` is `reduced`. An implementation may
accept further keyword options; a caller that wants to stay portable passes only these.

Until Phase 6 installs the real packages next to each other, the Studio ships stand-ins behind
the same signatures and `GET /health` says which implementation each stage is using.

## 5. Studio service (HTTP)

Local only: it binds to `127.0.0.1` (default port 8100), is never deployed, and the public site
never holds an ElevenLabs key. JSON everywhere; errors are
`{"error": {"code": "...", "message": "..."}}` with a 4xx/5xx status, as in the recognition API.
CORS allows the local web app's origins. Request and response shapes are in `contract.ts`
(`Studio*` types).

| Method and path | Purpose | Body → response |
|---|---|---|
| `GET /health` | is it up, is live conversion on, which implementation each stage uses | → `StudioHealth` |
| `GET /v1/personas` | the personas with what is ready for each | → `{ "personas": [ { "persona": Persona, "voices": { "<provider>": { "ready": bool, "reason": string \| null } }, "avatar": object \| null } ] }` |
| `GET /v1/maqamat` | the maqamat on offer | → `{ "maqamat": MaqamSpec[] }` |
| `GET /v1/credits` | balance, monthly cap, live reserve, and where the numbers come from | → `StudioCredits` |
| `POST /v1/estimate` | what a request would cost, and whether it would be allowed | `StudioEstimateRequest` → `StudioEstimate` |
| `POST /v1/uploads` | hand over a recording (multipart: `file`, `license`); it stays on the laptop | → `{ "upload_id": string, "duration_s": number }` |
| `POST /v1/performances` | make a performance | `StudioPerformanceRequest` → 202 `StudioJob` |
| `GET /v1/performances/{id}` | job state, and the performance once done | → `StudioJob` |
| `GET /v1/performances/{id}/files/{name}` | `performance.json`, the audio, `visemes.json`, `expression.json`, `pitch.json`, and since 1.2 the original excerpt (`original.mp3` or `original.wav`) | → the file |
| `GET /v1/tracks` (1.2) | the library tracks a persona may sing, sorted by title | → `{ "tracks": StudioTrack[], "eligible": number, "total": number }` |
| `GET /v1/tracks/{id}/audio` (1.2) | the preview of a listed track, as the file is (`audio/mpeg`), with byte ranges | → the file |

Error codes (`STUDIO_ERROR_CODES` in both mirrors): `bad_request`, `not_found`,
`unknown_persona`, `unknown_maqam`, `too_long`, `license_forbids_changes`, `live_disabled`,
`budget_exceeded`, `provider_unavailable`, `copyrighted_material`, `upload_too_large`, and since
1.1 `internal_error` (status 500, an unexpected failure, as in the recognition API). On the wire
`code` stays a plain string, so a newer service does not break an older page.

Optional since 1.1, and absent from anything written for 1.0:

- `StudioEstimateRequest` may carry `source`, `start_s`, `seed`, `allow_live` and `allow_long`.
  With a source the estimate looks at the real excerpt, so `cached` is exact; without one it is
  always false. `allow_live` defaults to true here: an estimate answers "what would this cost if
  I agreed?" and spends nothing either way.
- `StudioJob.warnings` and `Performance.warnings`: what the job could not do as asked, for
  example why it fell back to a local voice or that the maqam step was a stand-in.
- `StudioCredits.ledger.presentation`: true when the server was started in presentation mode
  (section 6). It is read-only.

Added in 1.2:

- `StudioTrack` is `{ "id": string, "title": string, "artist": string | null,
  "genre": string | null, "license": string, "license_url": string | null,
  "duration_s": number, "audio_url": string, "singing": TrackSinging | null }`. `audio_url` is the path
  `/v1/tracks/{id}/audio`, relative to the Studio's own address. `id` is what a library source
  names as `track_id`.
- `TrackSinging` is `{ "start_s": number, "sung": number, "share": number }`: the 15 seconds of the
  preview with the most singing, the part of that time that is sung and the part of its energy that
  is in the separated voice (both 0..1). Null when the song was not measured. It is a hint for the
  page, never a reason to refuse a song.
- `GET /v1/tracks` takes no parameters; the page filters by title and artist itself. A track is
  listed only when its licence allows a changed version (the same check a performance request
  goes through, section 3) **and** its audio file is in the Studio's library audio folder.
  `eligible` is the length of `tracks`; `total` is how many tracks the library knows, so the page
  can say how many were left out.
- `GET /v1/tracks/{id}/audio` answers `not_found` (404) for an id that is unknown, not eligible,
  or whose file is missing: it serves exactly the tracks the list offers. The id is looked up in
  the track list and never becomes part of a file path.

Added in 1.3:

- `TONIC_NOTES` is `["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]` in both
  mirrors. `StudioPerformanceRequest.tonic_note` (`TonicNote | null`, optional) names the tonic as one
  of them; the Studio also accepts the other spelling of a sharp or flat (`Db` for `C#`). It is turned
  into Hz in octave 3 (A4 = 440 Hz, equal temperament; `tonic_note_hz` in the Python mirror) and
  then treated exactly like `tonic_hz`: the maqam engine treats every octave of a tonic alike.
- A request carries `tonic_hz` or `tonic_note`, never both (`bad_request`); an unknown name is
  `bad_request` too. Neither has any effect without a `maqam_id`.

Pipeline order (roadmap 5.3): cut the excerpt → separate → convert the voice → extract pitch →
apply the maqam → mix → visemes. Converting before the maqam step means one paid conversion per
(excerpt, persona) serves every maqam for free.

## 6. Credit safety (binding)

| Rule | Mechanism |
|---|---|
| Nothing is spent by default | Live conversion is off unless `STUDIO_ELEVENLABS_LIVE=1` **and** the request says `allow_live: true`; otherwise `live_disabled` or a fall-through to a local provider |
| 15-second previews | Longer input is refused (`too_long`) unless the request sets `allow_long` |
| Never regenerate | Cache key = SHA-256 of (vocal audio, provider, model, voice id, mode, seed, parameters); a hit never calls the API and is labelled `cached` |
| Hard limits | Three independent stops: the key's own credit limit, the ledger's monthly cap and live reserve, and the off-by-default switch |
| True cost | The account balance is read before and after each call; the difference goes into the ledger |
| No paid billing | The service refuses live mode if the account's tier is not `free` or a credit-limit extension is set |
| Fallback | On quota, copyright or network errors the request falls through to `local-dsp`, labelled `local` |
| Honest labels | Every result carries its origin; `mock` and `local` are never shown as a voice conversion |
| Presentation mode | The live reserve is opened only by starting the server with `STUDIO_PRESENTATION=1`. It is a server-side switch: no request field can set it, and `GET /v1/credits` only reports it (`ledger.presentation`) |

**During development no code, test or script contacts an ElevenLabs host**, not even its free
endpoints: there is no account yet, and none is created here. The live provider is tested against
a fake server on localhost whose responses are written from the documented shapes. No API key
appears in code, tests, fixtures or logs; the key is read only from `services/studio/.env`, which
is git-ignored.

## 7. Who owns which files

One owner per path. Nobody edits a path they do not own, on any branch.

| Owner | Paths |
|---|---|
| Coordinator (frozen) | `docs/STUDIO_CONTRACT.md`, `docs/PERSONA_ROADMAP.md`, `packages/contracts/**`, `apps/web/src/lib/stage/contract.ts`, `apps/web/src/lib/stage/contract.test.ts`, `personas/*/persona.json` |
| Phase 2 — recognition | `services/api/**`, `pipeline/**`, `apps/web/src/components/eval/**`, `apps/web/src/components/result/**`, `apps/web/src/lib/eval2d/**`, `apps/web/src/lib/api/**`, `apps/web/src/app/evaluation/**`, `apps/web/src/app/about/**`, `apps/web/public/data/**`, `docs/API_CONTRACT.md`, `docs/RESULTS.md`, `docs/STATUS.md`, `docs/SYSTEM_DESIGN.md`, `docs/PRESENTATION.md`, `README.md`, `CLAUDE.md` |
| Phase 3 — Studio | `services/studio/**`, `personas/*/voice.json`, `docs/STUDIO.md` |
| Phase 4 — avatars | `apps/web/src/app/stage/**`, `apps/web/src/components/stage/**`, `apps/web/src/lib/stage/**` except `contract.ts` and `contract.test.ts`, `apps/web/src/components/speed/SingingAvatarCard.tsx`, `apps/web/src/lib/audio/lipsync.ts`, `apps/web/public/models/**`, `apps/web/public/stage/**`, `apps/web/package.json`, `apps/web/package-lock.json`, `assets/avatars/**`, `packages/visemes/**`, `personas/*/avatar.json`, `docs/AVATARS.md` |
| Phase 5 — maqam | `packages/maqam/**`, `docs/MAQAM_ENGINE.md` |
| Phase 6 — nobody until then | everything else, in particular `NOTICE.md`, the root `.gitignore`, `apps/web/src/app/layout.tsx`, `apps/web/src/components/site/**` (navigation), the home and Speed Lab pages, `apps/web/next.config.ts`, `apps/web/.env.example`, `.claude/**` |

What a phase needs in a Phase 6 file (a `NOTICE.md` entry, a navigation link, an environment
variable, a README command) it lists under "For Phase 6" in its own document instead of editing
the file. Files to ignore go in a `.gitignore` inside the phase's own folder.

## 8. Working rules while the phases run in parallel

- **Branches.** Each phase works in its own git worktree on its own branch, cut from
  `persona/shared-contracts`. Commit locally. No push, pull request, merge, rebase onto another
  phase, or deploy without the user's approval. Never work in the main checkout or in another
  phase's worktree.
- **The machine is shared.** A long recognition benchmark may be running. While
  `pgrep -f eval_speed_pitch.py` prints a process id: lightweight work only, one process at a
  time, single-threaded (`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1`),
  started with `nice -n 15`; no production web build, no rendering, no model inference, no test
  run longer than about a minute. Afterwards: at most four cores per phase, and say so in the
  report before anything that runs longer than ten minutes. Never stop or signal a process you
  did not start.
- **Environments.** Never install, upgrade or remove anything in the `anyspeed` conda
  environment: the benchmark runs from it. Each Python package gets its own virtualenv inside its
  own folder (`<folder>/.venv`, made with that environment's `python -m venv`). The web app gets
  its own `node_modules` in the worktree (`npm ci`).
- **Zero cost.** Free, open-source dependencies only; no paid service, trial or account.
- **Downloads.** Ordinary small packages from PyPI or npm are fine. Ask the user before
  downloading any asset (model, texture, audio, font, add-on), any model weights, or any single
  dependency above about 200 MB (PyTorch, Demucs): name, source, licence and size. Until the
  answer comes, carry on with what does not need it.
- **Licences.** Only CC0 or similarly free assets, recorded with source and licence in your
  document. No library song with a No-Derivatives licence is modified.
- **Tests.** Each part has its own tests that run without the other parts, without the network
  and without ElevenLabs.
- **Report** at the end of each working turn, in four parts: completed, pending dependencies,
  technical blockers, remaining work.

Final integration and end-to-end testing are Phase 6, not part of any of these branches.
