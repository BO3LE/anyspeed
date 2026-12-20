# Avatars and the Stage

Phase 4 of the persona studio ([`PERSONA_ROADMAP.md`](PERSONA_ROADMAP.md), [`STUDIO_CONTRACT.md`](STUDIO_CONTRACT.md)):
four original 3D characters, the mouth shapes and expression cues that drive them, and the page they perform on.

Everything here was written or generated in this repository. **No asset, add-on, model or font was downloaded**, and
nothing in this phase contacts ElevenLabs. Every number below was measured on this branch or comes from a source
listed at the end; where something could not be measured, it says so.

The branch is on contract 1.1 (`persona/shared-contracts` merged in): persona ids are open, so the cast is read
from the persona data (section 4), and a performance's `warnings` are shown on the Stage (section 7).

| What | Where |
|---|---|
| Character generator (Blender Python + NumPy) | `assets/avatars/` |
| The four models | `apps/web/public/models/personas/<id>.glb` |
| Poster images | `apps/web/public/stage/posters/<id>.webp` |
| How each avatar looks and behaves | `personas/<id>/avatar.json` |
| Mouth-shape and expression analyser | `packages/visemes/` |
| Sample performances (mock) | `apps/web/public/stage/samples/` |
| Stage logic (pure, unit-tested) | `apps/web/src/lib/stage/` |
| Stage components and page | `apps/web/src/components/stage/`, `apps/web/src/app/stage/` → `/stage` |
| Speed Lab singer card (reworked) | `apps/web/src/components/speed/SingingAvatarCard.tsx`, `apps/web/src/lib/audio/lipsync.ts` |

## 1. Research

Looked up on 20 December 2026. The question was how to get four distinct, expressive, lip-sync-ready characters at
zero cost, with a licence clean enough for a public repository, and no resemblance to any real person.

### Character sources considered

| Option | Licence | Size | Verdict |
|---|---|---|---|
| **Procedural, in Blender Python** (chosen) | Our own work. Blender is GPL; what you make with it is yours [1] | Nothing to download. Blender 5.2.2 LTS was already installed | Full control over the look, exactly the shape keys the contract needs, reproducible from scripts, no likeness risk from someone else's scan or sculpt |
| Quaternius, *Universal Base Characters* | CC0 according to the author's page [2] | Not measured (not downloaded) | Low-poly game characters. Whether they carry any face shape keys was not checked, since nothing was downloaded; the 15 mouth shapes, blinks and brows the contract needs would most likely have to be added by hand, which is the larger part of the work |
| Kenney character packs | CC0 for all assets [3] | Not measured | The same open question about face shape keys, in a simpler, toy-like style with little face to animate |
| MakeHuman through the MPFB 2 Blender add-on | Code GPLv3, bundled assets CC0 [4]; some community asset packs are CC-BY [5] | Not measured; it is an add-on, so it needs approval first | Realistic human proportions. That raises the chance of a face reading as a real person, and works against a stylised look. Kept as the fallback route |
| Ready Player Me | — | — | Not available: the service was wound down on 31 January 2026 after its acquisition [6]. The roadmap records this as the reason the inherited singer card's model address was dead |
| Mixamo characters | Free to use, but the raw files may not be redistributed [7] | — | Cannot be committed to a public repository |

### Lighting

A studio HDR image from Poly Haven would be CC0 [8], but its files are megabytes each (one 8K JPG is listed at
5.09 MB [9]) and it would be one more asset to host. The Stage instead builds its environment in code with
`RoomEnvironment`, which ships inside three.js (MIT, already a dependency) and is made for exactly this: a small
lit room passed through `PMREMGenerator` [10]. Three ordinary lights are added on top, the rim light in the
persona's own colour. No image file is loaded for lighting.

### Mouth shapes

- **The set.** The contract uses the 15 Oculus visemes: `sil PP FF TH DD kk CH SS nn RR aa E I O U`. Meta's reference
  lists the same 15 targets, writing the last three vowels as `ih`, `oh`, `ou` [11]. Models name their shape keys
  `viseme_<id>`.
- **The analyser.** Rhubarb Lip Sync was considered: it is MIT-licensed according to its ports' documentation and
  produces six to nine mouth shapes from a recording [12]. It was not used: it is a separate binary to download,
  it has fewer shapes than the contract's 15, and the contract asks for a NumPy-only stage. `packages/visemes` is
  our own classifier instead (section 5).

### Decision

Procedural characters, generated lighting, our own analyser. The cost is a simpler look than a hand-sculpted
character (section 9); the gain is that every byte in `public/models` can be rebuilt from the scripts in seven
seconds, and that there is nothing to attribute and nothing to ask permission for.

## 2. Art direction

One family, four people. All four share the construction, so they look like they belong to the same show:
a large smooth head on a bust, big eyes with an iris, a pupil and a highlight, simple painted brows, soft matte
skin, and clothes in flat, saturated colour. Nothing is textured: the models contain no images at all, only
vertex geometry and plain materials. Framing is head and shoulders.

What makes each one distinct is silhouette first, colour second, manner third.

| | Silhouette | Colour | Manner on stage (`expression.preset`) |
|---|---|---|---|
| **Rashed** — traditional Gulf tarab | White ghutra held by a black agal, short dark beard, dark bisht edged in gold over a white thobe | Gold on warm brown | `composed`: slow, small head movement, lowered lids on long notes, rare blinks |
| **Layan** — emotional Arabic tarab | Loosely draped cream shawl over centre-parted dark hair, emerald kaftan with gold embroidery, gold necklace | Emerald | `tender`: brows that follow the melody the most of the four, the strongest lean of the head, eyes that close on held notes |
| **Zayn** — modern pop | Swept-up quiff with faded sides, cobalt bomber jacket over a white tee, silver chain | Cobalt blue | `bright`: the liveliest: quick nods on each note, wide eyes, the fastest sway, the biggest resting smile |
| **Nova** — R&B | A cloud of dark curls, gold hoop earrings, violet jacket over a black high-neck top, gold chain | Violet | `smooth`: narrowed eyes, an easy sideways lean, half-lowered lids |

**No real person.** The faces are not modelled on anyone. Each is a set of numbers in its script (the head's width, height
and depth, jaw taper, chin, cheeks, nose, lip width and height, eye position, size and tilt, brow height and arch),
chosen for contrast between the four; no photograph, scan or
reference of a person was used, and no real name appears in any file. The names are those the roadmap assigned.
The costumes are ordinary garments of their kind, not any performer's stage dress.

Colours on the page follow [`DESIGN_BRIEF.md`](DESIGN_BRIEF.md): ink, lime and the existing card styles. Each
persona's own three colours (`accent`, `backdrop`, `glow`) come from its clothes and are used only inside the
stage frame and on its picker button.

## 3. How a character is built

`assets/avatars/avatarlib/` is NumPy geometry with a thin Blender layer on top.

- `face.py` — the head is a surface given by a radius in every direction, sampled on a polar grid whose pole
  sits at the mouth, so the lips get rings of dense, well-shaped quads. **Every shape key is the same surface
  evaluated in another pose**: there is no sculpting and no vertex ever lacks a counterpart.
- `body.py`, `wear.py` — bust, clothes, hair, head cloths, jewellery.
- `character.py` — puts a persona together from its parameters.
- `blender_io.py` — makes the Blender objects, shape keys, materials and bones, and exports glTF binary.
- `<persona>.py` — the parameters of one character.

Each model has two meshes, `Face` (carrying the shape keys) and `Outfit`, and three upright bones:
`Chest` → `Neck` → `Head`. Model space is glTF's: metres, +Y up, +Z towards the viewer.

**31 shape keys on `Face`:**

- the 15 visemes, `viseme_sil` … `viseme_U`;
- `eyeBlinkLeft`, `eyeBlinkRight`, and two correctives `eyeBlinkLeft_arc`, `eyeBlinkRight_arc` that keep a
  half-closed lid following the curve of the eye instead of cutting straight across it;
- `eyeWideLeft/Right`, `eyeSquintLeft/Right`;
- `browInnerUp`, `browDownLeft/Right`, `browOuterUpLeft/Right`;
- `mouthSmileLeft/Right`, `jawOpen`.

Head and neck are turned by rotating the `Head` and `Neck` bones.

### Rebuild

```bash
sh assets/avatars/build_all.sh
```

Runs Blender headless once per persona (one thread, low priority, no rendering), writes the four `.glb` files and
checks them. All four take 7 seconds on this machine (Apple M4 Pro), and the result is byte-for-byte identical
to what is committed. One persona: `sh assets/avatars/build_all.sh zayn`.

```bash
python3 assets/avatars/check_glb.py
```

Checks every model without Blender: size under 5 MB, the 31 shape keys by name, the three bones and that they
stand upright, every part skinned, no required glTF extensions, and no shape key applied at rest. It also prints
each model's vertex, triangle, material, image and animation counts.

```bash
python3 assets/avatars/write_avatar_json.py
```

Writes `personas/<id>/avatar.json` for the four characters generated here, and the website's copy of every
persona, `apps/web/src/lib/stage/personas.json`. The cast is read from the folders under `personas/`, not from
a list in the script (section 4). With `--check` it only reports whether the files are up to date.

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b -t 4 --python assets/avatars/render_posters.py
```

Renders the four poster images from the shipped models (Cycles, CPU, four threads). This is the only step that
renders; it is not part of `build_all.sh`.

```bash
packages/visemes/.venv/bin/python -m pytest -q assets/avatars/tests -p no:cacheprovider
```

Geometry tests and tests of the persona bundle, no Blender needed (20 tests). The virtualenv is the one
described in [`packages/visemes/README.md`](../packages/visemes/README.md).

## 4. `avatar.json`

Schema `anyspeed.persona.avatar/1`. One file per persona, next to its `persona.json`. Addresses are paths on the
website. The TypeScript type is `AvatarSpec` in `apps/web/src/lib/stage/personas.ts`, which also validates it.

```json
{
  "schema": "anyspeed.persona.avatar/1",
  "persona_id": "zayn",
  "model_url": "/models/personas/zayn.glb",
  "poster_url": "/stage/posters/zayn.webp",
  "description": "Zayn, a stylised 3D character with swept-up dark hair, wearing a cobalt bomber jacket over a white tee and a silver chain.",
  "colors": { "accent": "#2B59C3", "backdrop": "#16254A", "glow": "#8FB0FF" },
  "expression": {
    "preset": "bright",
    "brow_pitch": 0.6, "brow_energy": 0.3, "brow_furrow": 0.15,
    "eye_wide": 0.6, "eye_squint": 0.15, "lid_drop": 0.15,
    "head_nod": 0.065, "head_lift": 0.03, "head_sway": 0.07, "head_tilt": 0.05,
    "sway_hz": 0.42,
    "blink_every_s": [2.4, 4.4],
    "idle_smile": 0.4
  },
  "source": { "generator": "assets/avatars/zayn.py", "tool": "Blender (headless), procedural geometry", "third_party_assets": [] }
}
```

| Field | Meaning |
|---|---|
| `model_url`, `poster_url` | The model, and a still image for places without 3D (`null` if none) |
| `description` | The avatar in words: the text alternative of the 3D view |
| `colors` | `accent` from the clothes; `backdrop` a dark shade for the stage; `glow` a light shade for the rim light |
| `expression.preset` | A name for people. The numbers are what the Stage uses |
| `brow_pitch` | Inner brows rise this much per octave the melody is above the clip's median |
| `brow_energy`, `brow_furrow` | Brows rise with loudness; draw down on loud notes below the median |
| `eye_wide`, `eye_squint`, `lid_drop` | Eyes widen on loud high notes; narrow with loudness; lids lower on sustained loud notes |
| `head_nod`, `head_lift`, `head_sway`, `head_tilt` | Radians: dip on the start of a note, chin lift with loudness, slow turn to either side, lean per octave |
| `sway_hz` | Turns per second of the slow sway |
| `blink_every_s` | Shortest and longest gap between blinks, in seconds |
| `idle_smile` | Resting smile while nothing plays |
| `source` | The script that generates the model, and any third-party assets in it (none) |

Weights are 0 to 1. The four presets:

| | `brow_pitch` | `eye_wide` | `eye_squint` | `lid_drop` | `head_nod` | `head_sway` | `head_tilt` | `sway_hz` | `blink_every_s` | `idle_smile` |
|---|---|---|---|---|---|---|---|---|---|---|
| Rashed, `composed` | 0.55 | 0.15 | 0.25 | 0.55 | 0.03 | 0.035 | 0.03 | 0.16 | 3.4–5.8 | 0.15 |
| Layan, `tender` | 0.9 | 0.2 | 0.2 | 0.75 | 0.025 | 0.04 | 0.075 | 0.2 | 2.8–5.0 | 0.25 |
| Zayn, `bright` | 0.6 | 0.6 | 0.15 | 0.15 | 0.065 | 0.07 | 0.05 | 0.42 | 2.4–4.4 | 0.4 |
| Nova, `smooth` | 0.65 | 0.25 | 0.45 | 0.45 | 0.035 | 0.06 | 0.08 | 0.28 | 2.8–5.2 | 0.3 |

### Adding a persona

Nothing in the Stage's code names the four built-in characters. A fifth one is data:

1. a folder `personas/<id>/` with `persona.json` and `avatar.json`. The id is any lower-case slug the contract
   accepts (`isPersonaId`), and both files must carry it;
2. a model at the address `avatar.json` gives, with the shape keys and bones of section 3
   (`python3 assets/avatars/check_glb.py` checks the files in `public/models/personas`);
3. one run of `python3 assets/avatars/write_avatar_json.py`, which copies the folder into the website's bundle.
   A persona the script does not generate keeps its own `avatar.json` untouched.

The persona then appears in the cast at the place its `order` asks for, with the next digit key, and performances
whose `persona_id` is its id are listed under it. `readPersonaBundle` in `lib/stage/personas.ts` checks every
entry when the site is built and names the persona and the fault if a file is wrong.

This was tried end to end on the development server with a temporary persona `guest-five` (a copy of one model
under a new name, one copied sample; removed again afterwards): it showed as the fifth of the cast, the `5` key
chose it, its model and colours loaded, and its sample played with lip-sync. Tests cover the same with a made-up
fifth id, in the website (`personas.test.ts`, `manifest.test.ts`) and in the generator (`test_avatar_json.py`).

## 5. Mouth shapes from a vocal: `packages/visemes`

```python
import visemes
viseme_track, expression_track = visemes.analyse(vocal, sample_rate, pitch=None)
```

NumPy only, in its own virtualenv ([README](../packages/visemes/README.md)). It returns the contract's
`VisemeTrack` and `ExpressionTrack`. It is a vowel-and-energy classifier, as the roadmap describes:

1. loudness separates sound from silence, with the boundaries refined on a 5 ms grid;
2. sound with a pitch is a vowel, told apart by its first two formants (linear prediction, against the
   Peterson & Barney vowel targets [13]), or a nasal when it is quiet and dull;
3. sound without a pitch is a fricative, told apart by where its energy sits;
4. a short silence between two sounds is the closure of a stop, named after the burst that ends it.

`visemes/synth.py` is a small formant synthesiser. It gives the tests audio whose content is known exactly, and it
sings the sample performances. Tests: `packages/visemes/.venv/bin/python -m pytest -q packages/visemes` (27 tests).

## 6. Sample performances

`apps/web/public/stage/samples/`: eight clips, two per persona, listed in `index.json`. Each folder holds
`performance.json`, `audio.mp3`, `visemes.json` and `expression.json`. Rebuild with
`packages/visemes/.venv/bin/python packages/visemes/scripts/make_samples.py` (needs `ffmpeg` on the path for MP3).

They are **synthesised by our own formant synthesiser** singing vowels and nonsense syllables on scale degrees.
None is a song from the library, a recording of a person, or the output of any voice service. Each is labelled
accordingly: `origin: "mock"`, `provider: "mock"`, `source.kind: "sample"`, licence `CC0-1.0`, `credits_charged: 0`.
The Stage shows the origin as a badge on every performance.

| Sample | Persona | Maqam | Length | Cues | `audio.mp3` |
|---|---|---|---|---|---|
| `rashed-hijaz-vocalise` | Rashed | hijaz | 13.557 s | 12 | 108,897 bytes |
| `rashed-rast-hum` | Rashed | rast | 10.825 s | 12 | 87,163 bytes |
| `layan-bayati-vocalise` | Layan | bayati | 12.291 s | 21 | 98,866 bytes |
| `layan-nahawand-lullaby` | Layan | nahawand | 11.5 s | 32 | 92,596 bytes |
| `zayn-pop-hook` | Zayn | — | 10.2 s | 41 | 82,148 bytes |
| `zayn-pop-syllables` | Zayn | — | 7.129 s | 24 | 57,488 bytes |
| `nova-rnb-run` | Nova | — | 11.057 s | 10 | 89,044 bytes |
| `nova-rnb-swell` | Nova | — | 10.075 s | 13 | 81,103 bytes |

The whole folder is 836 kB on disk. `packages/visemes/samples/truth/` records what each sample really contains,
phoneme by phoneme with times: the synthesiser's own script. That is what the timing measurement in section 8
compares the mouth against.

## 7. The Stage

`/stage` is reachable by its address. It is not in the navigation (section 10).

- **One canvas, the whole cast.** The cast is whatever the persona data holds (section 4): four characters today.
  All their models load when the page opens and stay in the scene; switching
  shows one and hides the others, so a switch loads nothing. After loading, each model is drawn once into a
  16×16 off-screen target so its shaders are compiled before it is first shown.
- **Lip-sync against the audio clock.** A plain `<audio>` element plays the clip. The mouth is a function of time:
  `mouthAt(track, t)` in `lib/stage/visemes.ts` cross-fades neighbouring cues over 90 ms, centred on the cue, and
  the mouth is asked for 20 ms ahead of the sound. Time comes from `audio.currentTime`, smoothed between its
  updates by `MediaClock`. **There is no Web Audio anywhere on the playback path**: no `AudioContext`, no analyser
  node. A test fails if one of those names appears in the Stage or singer-card files.
- **Two layers.** Visemes own the mouth. The expression layer owns brows, eyes, lids and head, and is also a
  function of time (`expressionAt`), read from the `ExpressionTrack` (loudness, melody, note starts) through the
  persona's preset. Because both are functions of time and not of the previous frame, the result does not depend
  on the frame rate, and seeking lands on the right face immediately.
- **Draws only when needed.** The canvas renders on demand. Frames are requested only while the page is visible,
  the stage is on screen, and something is moving: playback, a blink, the face relaxing after pause. Idle, it
  draws nothing.
- **Reduced motion.** With the system setting on, the head stays still, brows and eyes move at half strength, and
  nothing eases in or out. The mouth and blinks still work, since the mouth carries the meaning.
- **Lighting** is generated in code (section 1); tone mapping is three.js's neutral curve.
- **Keyboard.** A digit chooses a persona by its place in the cast (`1`–`4` today), `Space` or `K` plays and
  pauses, `←` `→` seek two seconds. The cast is a radio group (arrow keys, Home, End), the performance list and
  the seek bar are ordinary controls.
- **Origin badge** on every performance: `live`, `cached`, `local` or `mock`, with one sentence saying what that
  means. A `local` or `mock` performance is stated not to be a voice conversion, and the ElevenLabs credit line
  is shown on everything ElevenLabs converted.
- **Warnings.** When a performance carries `warnings` (contract 1.1: what the studio could not do as asked, such
  as a fall-back to a local voice), they are listed under the origin note, as written. Without warnings nothing
  is drawn. Checked in the browser with a temporary sample carrying two warnings.
- Without WebGL, or if a model fails to load, the page says so and gives the avatar's description in words; the
  audio still plays.

### The Speed Lab singer card

The inherited card analysed the playing sound with Web Audio (`wawa-lipsync`), which the roadmap retires. It now:

1. reads the same WAV the `<audio>` element plays (`fetch` of its blob address, decoded by the app's existing
   WAV reader in `lib/audio/wav.ts`);
2. computes a loudness envelope in 10 ms steps and turns it into a `VisemeTrack` and an `ExpressionTrack`
   (`lib/audio/lipsync.ts`);
3. plays them on the Stage's canvas, framed on the head, against the element's clock.

A full mix is not a solo voice, so this mouth follows loudness, not words, and the card says so. The card's props
are unchanged, so `SpeedLab.tsx` compiles untouched. `wawa-lipsync` and `@react-three/drei` are removed from
`apps/web/package.json`; the card shows when `NEXT_PUBLIC_SINGER_MODEL_URL` points at a model.

## 8. Measurements

Measured on 20 December 2026 on this branch.

### Sizes

| Model | File | gzip −9 | brotli q9 | Vertices | Triangles | Materials |
|---|---|---|---|---|---|---|
| `rashed.glb` | 4,060,980 bytes (4.06 MB) | 1,825,298 | 1,503,810 | 21,742 | 41,246 | 19 |
| `layan.glb` | 3,017,808 bytes (3.02 MB) | 1,269,001 | 1,060,189 | 18,489 | 35,056 | 17 |
| `zayn.glb` | 2,986,960 bytes (2.99 MB) | 1,250,450 | 1,013,104 | 16,668 | 31,482 | 16 |
| `nova.glb` | 3,207,288 bytes (3.21 MB) | 1,265,739 | 1,045,075 | 21,677 | 41,146 | 16 |
| **all four** | 13,273,036 bytes | 5,610,488 | 4,622,178 | | | |

Every model is under the 5 MB limit, with 0 images and 0 animations. About two thirds of each file is shape-key
data (69 % of Rashed's buffer, 67 % of Zayn's); 576 of 682 shape-key accessors (612 of 744 for Rashed) are
already stored sparsely. Posters: 19,162, 18,052,
19,066 and 24,616 bytes (Rashed, Layan, Zayn, Nova), 480×600 WebP.

### Mouth timing against the sound

`npm test -- timing` in `apps/web` prints these figures. The test runs the same `mouthAt` the Stage draws with,
over all eight samples, against the synthesiser's record of what was sung. Target: the mouth closes on silence
and opens on a sustained vowel within 80 ms.

| | Events | Within 80 ms | Median | Latest | Notes |
|---|---|---|---|---|---|
| **Opens** on a sustained vowel | 35 | 35 of 35 | 22 ms early | 0 ms | Longest time open before any sound: 32 ms. A further 22 vowels are sung on from another vowel with the mouth already open, and are counted apart |
| **Closes** on silence | 19 | 19 of 19 | 20 ms after | 25 ms after | Never shut while the voice still sounded |
| Mouth open **during silences** | | | | | 0 % of silent time, in every sample |

"Early" opens are the mouth opening during the consonant that leads into the vowel, when the voice has already
started. The earliest, 271 ms, is in `zayn-pop-hook`: the long vowel follows two quick "na" syllables, and the
analyser reads the short `n` between them as a rounded vowel instead of a nasal (a limit listed in section 9),
so the mouth stays open from the syllable before.

Per sample (opens within tolerance / timed, vowels held from another; closes within tolerance / timed, latest close):

| Sample | Opens | Held | Closes | Latest close |
|---|---|---|---|---|
| `rashed-hijaz-vocalise` | 3 / 3 | 4 | 2 / 2 | 23 ms |
| `rashed-rast-hum` | 5 / 5 | 0 | 2 / 2 | 24 ms |
| `layan-bayati-vocalise` | 3 / 3 | 2 | 2 / 2 | 22 ms |
| `layan-nahawand-lullaby` | 5 / 5 | 7 | 2 / 2 | 24 ms |
| `zayn-pop-hook` | 6 / 6 | 3 | 4 / 4 | 24 ms |
| `zayn-pop-syllables` | 5 / 5 | 3 | 3 / 3 | 25 ms |
| `nova-rnb-run` | 3 / 3 | 2 | 2 / 2 | 24 ms |
| `nova-rnb-swell` | 5 / 5 | 1 | 2 / 2 | 20 ms |

**What this does and does not show.** It is timing in media time: mouth shape against the audio file's own
timeline. It includes the analyser's error and the blending. It does not include the delay between the browser's
clock and the loudspeaker, or the display's own latency, which cannot be measured from inside a page.

### In the browser, development server

Checked in Chromium (the desktop app's browser pane) against the development server.
The pane was not on screen during the check, so the browser throttled animation frames to roughly 12 per second.
That makes the frame-dependent figures below pessimistic, and makes frame rate itself unmeasurable here.

| What | Result |
|---|---|
| Stage clock against `audio.currentTime`, sampled over 4 s of playback | −7.0 ms to +10.6 ms, median +0.2 ms |
| Persona switch, key press to first frame of the new character, 11 switches | 84–190 ms, median 91.5 ms; the 190 ms was the first switch after loading. Target: under 500 ms |
| Idle | No frames drawn over 2 s with nothing playing |
| Playback | Mouth opens and closes with the clip (openness reached 0.81–0.83 on open vowels), badge shows "Singing" |
| Keyboard | `Space` plays, `→` moved 1.44 s to 3.44 s, `K` pauses, `1`–`4` switch, arrow keys move through the cast |
| Layout | No horizontal overflow at 1280 px or at 375 px wide (two overflows found at phone width were fixed) |
| Speed Lab | Page compiles and runs with mock data; with `NEXT_PUBLIC_SINGER_MODEL_URL=/models/personas/zayn.glb` the card shows Zayn, and the mouth moves with a stretched song at 1.35× |
| Console | No errors. One three.js deprecation warning (`THREE.Clock`), raised inside `@react-three/fiber` |

### Production build

`npm run build` in `apps/web` (Next.js 16.4.6, Turbopack), then `next start`, opened in the same Chromium pane.
The build was made with `NEXT_PUBLIC_API_MOCK=1`, because no recognition API was running here, and with
`NEXT_PUBLIC_SINGER_MODEL_URL=/models/personas/zayn.glb` so that the singer card is in it.

| What | Result |
|---|---|
| Build | Succeeds in 5.2 s (18.0 s of processor time in user mode, 2.5 s in the system). All 13 routes are generated; `/stage` and `/speed-lab` are prerendered as static pages |
| `/stage`, first load after the server started | Stage ready 5.1 s after navigation, with nothing cached and the server cold |
| `/stage`, reloaded | Stage ready after 1.0 s at 1280 px and after 1.0 s at 375 px (models revalidated from the browser's cache) |
| Models over the wire | `next start` sends `.glb` as `model/gltf-binary` with gzip: 1,883,750 + 1,319,771 + 1,297,169 + 1,326,910 = 5,827,600 bytes for the four, against 13,273,036 on disk. `cache-control: public, max-age=0` with an ETag, so every visit revalidates |
| Script for the page | 25 files, 544,182 bytes over the wire, 1,865,146 bytes unpacked |
| Poster thumbnails | Served through `/_next/image` at 96 px: 2,302 to 2,974 bytes each |
| Sample audio | `audio/mpeg` with `accept-ranges: bytes`, so seeking works |
| Playback | Mouth opens with the clip (openness 0.81), badge shows "Singing", `→` moved 4.41 s to 6.49 s, `K` pauses |
| Idle | No frames drawn over 2 s |
| Persona switch | React finishes the switch 1.2 to 4.5 ms after the key press (median 4.0 ms, 8 switches). The new character is drawn on the next animation frame; how long that takes could not be measured here (see below) |
| 375 px wide | No horizontal overflow on `/stage`; the stage is 335 × 419 px; play and pause work |
| `/speed-lab` | Works at 1280 px and at 375 px: the song is stretched, the singer card shows Zayn (only `zayn.glb` is fetched), the mouth moves during playback. Page ready with the stretched audio 0.8 s after navigation |
| Console | No errors on either page. The same `THREE.Clock` deprecation warning |

**Compared with the development server:** nothing behaved differently. The pages are faster to become ready
(about 1 s against about 8 s with the development compiler), and the development indicator is gone.

**What could not be measured on it.** During this check the pane was hidden and the browser delivered about
2 animation frames per second. Anything that waits for a frame is therefore meaningless here: "key press to first
frame" read 1.0 to 1.6 s, and the stage clock, which is only updated on a frame, lagged by up to a second. Those
readings describe the hidden pane, not the page, and are not reported as results. The figures of the previous
section, taken at about 12 frames per second, remain the best available.

**Seen on the way, outside this phase's files:**

- On `/speed-lab` at 375 px, the search field and the song list in the "Pick a song" card are 305 px wide inside
  a 285 px box, so they run 20 px past the card's padding on the right. The page itself does not scroll sideways.
- With mock data on, the site's fixed "MOCK DATA" pill sits over the end of the Stage's caption line at 375 px.
  It is not shown on a build without mock data.

### Tests

| Suite | Command | Result |
|---|---|---|
| Website (all of `apps/web`, Stage logic and the contract's own test included) | `npx vitest run` | 180 tests in 22 files pass |
| Type check, lint | `npx tsc --noEmit`, `npx eslint` | clean |
| Analyser | `pytest -q packages/visemes` | 27 pass |
| Generator geometry and persona bundle | `pytest -q assets/avatars/tests` | 20 pass |
| Models | `python3 assets/avatars/check_glb.py` | no problems |

## 9. Limits

**Not checked**

- **Safari on macOS and on iPhone.** There is no way to run them from here. This matters most for the audio
  clock: `currentTime` advances in steps, which is what `MediaClock` smooths, and how Safari steps it has not been
  observed. The smoothing has only been exercised in Chromium and in unit tests.
- **Frame rate, and switch time on the production build.** The browser pane was hidden during every check, and a
  hidden page gets few animation frames (about 12 per second in the first check, about 2 in the second). The
  switch time in section 8 is from the development server at 12 frames per second.
- **The real site's configuration.** The production build was made with mock data, since no recognition API was
  running here. The Stage does not use the API; the Speed Lab does.
- **Reduced motion in a real browser.** The logic is unit-tested; the setting could not be switched on in the pane.
- **Sound to the ear.** Timing was measured in media time only; nobody listened while watching.

**The analyser**

- It never emits `TH` or `RR`, and cannot tell `m` from `n` or `f` from `th`: those pairs sound alike and differ
  mostly in what the lips do. An `r` or `l` shows as the vowel beside it.
- Formants of notes above about 400 Hz are unreliable for any method, since the harmonics are too far apart to
  outline them. A high `i` can flicker between `I` and `U`; a short low `m` before a rounded vowel can read as `U`.
- It was tuned and tested on synthesised voices. It has not met a real separated vocal yet (that needs Phase 3's
  pipeline), and real vocals will be harder: vibrato, breath, reverb and leftover accompaniment.
- Closures shorter than the 90 ms blend are softened: the lips of a fast `p` or `b` do not fully meet.

**The models**

- 16 to 19 materials each means as many draw calls per character. It is no problem for one character on screen;
  it would be for a crowd.
- Rashed, at 4.06 MB, has the least room under the 5 MB limit.
- All four are loaded up front: 13.3 MB before compression. That is what makes switching instant, and it is a
  lot on a slow connection.
- Stylised and simple by construction: the shoulders are one cape-like volume, there are no hands, the teeth
  and tongue are simple shapes, and hair is a solid volume, not strands. Beard and hairline edges are slightly stepped. The hem of the
  ghutra and the shawl shows steps in a wide framing; the Stage's framing and the fade at the bottom of the frame
  hide them.

**The singer card** follows loudness, not words, and reads WAV only (which is what the Speed Lab plays).

## 10. For Phase 6

1. **Navigation.** `/stage` has no link anywhere, as instructed. Add it where the persona studio is introduced.
2. **`NOTICE.md` and the licence of our own assets.** Nothing third-party was added. To record: the models,
   posters and sample audio are original work generated by scripts in this repository (the samples already carry
   `CC0-1.0` in their manifests; the team should decide the licence for the models and posters); `RoomEnvironment`
   comes with three.js (MIT). If `NOTICE.md` or the README mention `wawa-lipsync` or `@react-three/drei`, those
   lines can go: both packages were removed.
3. **Show the singer on the Speed Lab.** Set `NEXT_PUBLIC_SINGER_MODEL_URL` (for example
   `/models/personas/zayn.glb`) for the website's build. Unset, the card stays hidden exactly as before.
4. **Dead plumbing in the Speed Lab.** `SpeedLab.tsx` still passes `onTapReady={setLipsyncTap}` to the card and
   `onBeforePlay={beforePlay}` to the player; they existed to connect Web Audio before playback. The card accepts
   `onTapReady` and never calls it. Both can be deleted, along with `BufferPlayer`'s `onBeforePlay` if nothing
   else uses it. The comment above `SINGER_MODEL_URL` in `src/lib/site.ts` still gives `/models/singer.glb` as its
   example.
5. **Production build: done here**, with mock data (section 8). `/stage` and `/speed-lab` are prerendered as
   static pages and work from `next start`. Left for you: the same check on the real configuration, and two
   layout points in files that are yours, both at 375 px: the "Pick a song" card of the Speed Lab runs 20 px past
   its padding, and the "MOCK DATA" pill covers the end of the Stage's caption when mock data is on.
6. **Serving the models.** `next start` gzips `.glb` (5.8 MB over the wire for the four) and sends
   `cache-control: public, max-age=0`. Check what the host does with the same files, and consider a cache header
   for `/models/**` and `/stage/**` in `next.config.ts`. The file names are not content-hashed, so not `immutable`.
7. **Real performances and personas.** The Stage reads a `PerformanceIndex` from `SAMPLES_INDEX_URL` in
   `lib/stage/manifest.ts`; `loadIndex(indexUrl)` takes any other index of the same shape, so wiring the Studio's
   output in is a matter of passing its index address. A performance may be for any valid persona id; one whose
   persona is not in the cast is loaded but not listed. The cast itself comes from the bundled copy of
   `personas/` (section 4); if it should come from `GET /v1/personas` instead, `readPersonaBundle` takes any
   object of the same shape. `warnings` on a performance are shown as they are. The pipeline's viseme stage is
   `visemes.analyse(...)`.
8. **Check on Safari and an iPhone**, by ear and eye: play a sample, watch the lips against the sound, switch
   personas during playback, lock and unlock the phone.
9. **`?debug`.** With `?debug` in the address, `/stage` exposes its live numbers as `window.__anyspeedStage` for
   measuring. It is read-only and harmless; remove it if you prefer.
10. **Commands for the README / `CLAUDE.md`:** the rebuild commands in section 3, and the two virtualenv lines
    in `packages/visemes/README.md`.

## 11. Contract change requests

None. The contract, the roadmap, `packages/contracts`, `lib/stage/contract.ts` and the `persona.json` files were
used as they are, and contract 1.1 was merged in from `persona/shared-contracts` without a conflict.

One observation, not a request: the contract's viseme ids write the last three vowels as `I`, `O`, `U`, where
Meta's reference writes `ih`, `oh`, `ou` [11]. A model made elsewhere for the Oculus set may name its shape
keys `viseme_ih` and so on; `bindRig` would then need a small alias table. Our four models use the contract's names.

## 12. Downloads needing approval

None were needed and none were made. If the team later wants a more detailed look than the procedural characters
give, the route researched above is the MPFB 2 add-on for Blender (code GPLv3, bundled assets CC0 [4]); its
download size was not measured and it would need approval first.

## 13. Phase 6: what was done with section 10 (20 December 2026)

1. Navigation: "Stage" is in the header and the footer. Its link is not prefetched, because a
   prefetched link made every page download the 3D code.
2. `NOTICE.md` has the entries; neither `wawa-lipsync` nor `@react-three/drei` was mentioned
   anywhere. The licence of the models and posters is still the team's to choose.
3. The Speed Lab's singer stays off by default; the example in `.env.example` is corrected.
4. The dead plumbing is removed (`onTapReady`, `onBeforePlay`, `lipsyncTap`).
5. Production build on the real configuration: done. At 375 px in mock mode nothing in the Speed
   Lab's "Pick a song" card passes its padding (the worst case measured is a 6 px stroke inside a
   drawing), and the "MOCK DATA" pill is smaller on phones and sits clear of the caption's text.
6. `next.config.ts` sends `Cache-Control: public, max-age=86400, stale-while-revalidate=604800` for
   `/models/**`, `/stage/samples/**` and `/stage/pack/**`. What the host does with `.glb` files
   (compression) is not checked: nothing is deployed.
7. Real performances: the Stage reads a pack named by `NEXT_PUBLIC_STAGE_INDEX_URL`, and what the
   Studio makes during a session. Songs are grouped, with one button per maqam version.
8. Safari and an iPhone: checked in WebKit only (desktop, phone size, touch): sound starts on tap,
   the session type is `playback`, a persona switch keeps singing. Safari itself, a real phone,
   and lips against sound by eye are still open.
9. `?debug` is kept.
10. The commands are in the README and `CLAUDE.md`.

The cast no longer waits for all four models: the persona on stage loads alone first, the others
follow. Cold load on this machine: first character after 2.2–2.5 s in headless Chromium and 1.1 s
in headless WebKit (before the change the page waited for all four, 5.8 MB as served).

## Sources

1. Blender Foundation, FAQ and licence pages: what you create with Blender is your sole property. <https://www.blender.org/support/faq/>
2. Quaternius, *Universal Base Characters*. <https://quaternius.com/packs/universalbasecharacters.html>
3. Kenney, support page: all game assets are CC0. <https://kenney.nl/support>
4. CG Channel, "Check out open-source Blender character generation plugin MPFB 2", 11 March 2025. <https://www.cgchannel.com/2025/03/check-out-open-source-blender-character-generation-plugin-mpfb-2>
5. MakeHuman Community, asset packs FAQ. <https://static.makehumancommunity.org/assets/assetpacks/faq.html>
6. TechCrunch, "Netflix acquires gaming avatar maker Ready Player Me", 19 December 2025. <https://techcrunch.com/2025/12/19/netflix-acquires-gaming-avatar-maker-ready-player-me/>
7. Adobe Community, "Mixamo FAQ: licensing, royalties, ownership, EULA and TOS". <https://community.adobe.com/t5/mixamo-discussions/mixamo-faq-licensing-royalties-ownership-eula-and-tos/td-p/13234775>
8. Poly Haven, FAQ: all assets are CC0. <https://polyhaven.com/faq>
9. Poly Haven, "Ballroom" HDRI page. <https://polyhaven.com/a/ballroom>
10. three.js documentation, `RoomEnvironment`. <https://threejs.org/docs/pages/RoomEnvironment.html>
11. Meta, Oculus Lipsync viseme reference. <https://developers.meta.com/horizon/documentation/unity/audio-ovrlipsync-viseme-reference/>
12. Rhubarb Lip Sync, as described by its WebAssembly port's README (the original repository's licence file was not opened). <https://unpkg.com/rhubarb-lip-sync-wasm@0.1.8/README.md>
13. G. E. Peterson and H. L. Barney, "Control methods used in a study of the vowels", *Journal of the Acoustical Society of America* 24, 1952.
