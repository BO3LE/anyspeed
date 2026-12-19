# The maqam engine

Phase 5 of the persona studio ([PERSONA_ROADMAP.md](PERSONA_ROADMAP.md)). The engine takes a sung
vocal and moves its notes onto the intervals of an Arabic maqam: Nahawand, Hijaz, Rast, Bayati or
Saba. It is a Python library in [`packages/maqam/`](../packages/maqam/) that implements section 4
of [STUDIO_CONTRACT.md](STUDIO_CONTRACT.md).

This document is the research note the roadmap asks for. Every number in it is either measured by
`packages/maqam/scripts/evaluate.py` (and then it is in
[`packages/maqam/results/evaluation.md`](../packages/maqam/results/evaluation.md)), computed from
the interval tables in `packages/maqam/maqam/data/maqamat.json`, plain arithmetic, or taken from a
source named next to it.

## 1. In short

**What it does.** It finds the pitch curve of the vocal, the notes in it, the tonic and the scale
the melody is in. Each note keeps its place in the scale (its degree) and its octave, and moves to
where the target maqam puts that degree. Vibrato and ornaments are kept as they were around the
new note centre. The voice is rebuilt with the WORLD vocoder with its spectral envelope untouched,
so the formants, and with them the identity of the voice, stay where they were. The result has
the input's length and sample rate.

**What was measured.** All of it on vocals synthesised for the purpose, whose notes are known
exactly; no recording of a person was used.

<!-- summary:start -->
- **Interim.** The full evaluation has not been run: it has to wait for the shared benchmark
  (contract section 8). The figures below come from the quick subset of the evaluation and from
  the test suite, at a 16 kHz sample rate. Section 4 says exactly what was and was not run.
- **Notes land on the maqam.** For all five maqamat on the four test vocals, 100% of note centres
  were within 15 cents of the target degree (19 to 23 notes per vocal; the bar is 80%).
- **Formants stay.** On a ±150-cent move of one test vowel the spectral envelope moved 8 and 12
  cents; with a plain resampling shift, measured the same way, it moved 130 and 140.
- **Tonic detection** was right, within 5 cents, on the four test vocals. It was wrong by a
  fourth on a fifth melody built to be hard (it ends on the fifth); the engine now reports that
  case as uncertain and names the true tonic as the alternative.
<!-- summary:end -->

**What it does not do.** It changes interval sizes and nothing else. A maqam is also a melodic
path, habitual phrases and modulations, and the engine creates none of them (section 5). Whether
the result sounds like the maqam to someone who knows it has not been checked by anyone: I cannot
listen, and section 6 says what that check needs.

## 2. Foundations

### 2.1 Cents and ratios

The size of an interval between two frequencies is measured in cents:

    cents = 1200 × log2(f2 / f1)

An octave (ratio 2) is 1200 cents. In twelve-tone equal temperament every semitone is 100 cents.
A "quarter tone" in the 24-tone spelling of Arabic music is 50 cents. Cents add where ratios
multiply, which is why the engine does all its work in cents and converts to hertz only at the
two ends.

Some sizes for orientation (arithmetic):

| ratio | cents | what it is |
|---|---|---|
| 3/2 | 701.96 | pure fifth |
| 4/3 | 498.04 | pure fourth |
| 9/8 | 203.91 | Pythagorean whole tone |
| 32/27 | 294.13 | Pythagorean minor third |
| 5/4 | 386.31 | pure major third |
| 27/22 | 354.55 | the neutral third attributed to Zalzal, 8th century (Abu Shumays 2009) |

The acceptance bar of this phase is 15 cents. At a tonic of 220 Hz, 15 cents is 1.9 Hz and a
quarter tone is 6.4 Hz.

### 2.2 The five maqamat

A maqam scale is built from short building blocks called ajnas (singular jins), usually two,
chained at a note called the ghammaz ([MaqamWorld](https://www.maqamworld.com/en/maqam.php)). The
table below is the roadmap's nominal table, with the ajnas each row encodes and the step sizes
that follow from it.

| Maqam | Nominal degrees (cents above the tonic) | Steps | Ajnas this row encodes | Backing |
|---|---|---|---|---|
| Nahawand | 0 200 300 500 700 800 1100 | 200 100 200 200 100 300 100 | Nahawand on the tonic, Hijaz on the 5th | full |
| Hijaz | 0 100 400 500 700 800 1000 | 100 300 100 200 100 200 200 | Hijaz on the tonic, Nahawand on the 4th | full (see below) |
| Rast | 0 200 350 500 700 900 1050 | 200 150 150 200 200 150 150 | Rast on the tonic, Rast on the 5th | reduced |
| Bayati | 0 150 300 500 700 800 1000 | 150 150 200 200 100 200 200 | Bayati on the tonic, Nahawand on the 4th | reduced |
| Saba | 0 150 300 400 700 800 1000 | 150 150 100 300 100 200 200 | Saba on the tonic, Hijaz on the 3rd, Ajam on the 6th | reduced |

Three things about this table need saying.

- **Each row is one form of its maqam, not the only one.** MaqamWorld lists a second common upper
  jins for four of the five: Kurd on the 5th for Nahawand (which lowers the seventh to 1000),
  Rast on the 4th for Hijaz and for Bayati (which raises the sixth by about a quarter tone), and
  Nahawand on the 5th for Rast (which lowers the seventh to 1000). The engine uses the roadmap's
  row and no other.
- **Saba does not repeat at the octave.** In Abu Shumays's Saba preset the note above the seventh
  is a flattened octave (D♭ above a tonic of D), not the tonic again. The engine's tables are
  seven degrees that repeat every 1200 cents, so a melody that climbs past the seventh in Saba
  lands on the tonic's octave, which a Saba would not do.
- **"Backing"** is the roadmap's judgement of whether a 12-tone accompaniment can stay under the
  vocal: `full` when every degree lies on the 12-tone grid, `reduced` (drums, bass and a drone,
  harmony muted) when a degree lies between the keys. For Hijaz the roadmap says "full backing or
  reduced, by ear"; the contract's type allows only one value, so the table says `full` and the
  choice by ear is left to Phase 6 (section 7).

### 2.3 How performed intonation departs from the nominal table

The 24-tone table is a way of writing the scales down. It is not how they are tuned.

- **It was tested and rejected.** At the 1932 Cairo conference on Arabic music a qanun was tuned
  to 24 equal steps and musicians were asked to play it; they found it out of tune and retuned it
  (Abu Shumays 2009, p. 2). Abu Shumays's guide to his tuning presets makes the same point about
  today's acoustic instruments, and says the tuning varies considerably.
- **Fourths and fifths are not tempered.** The presets put the fourth at 498 cents and the fifth
  at 702 or 707, not 500 and 700, and the whole tone at 204. This accounts for the small
  differences of 2 to 7 cents in the tables below.
- **The "half-flat" notes are not at the halfway point, and not at one point.** The third of
  Rast is 342, 351 or 356 cents in three of Abu Shumays's presets, against a nominal 350. The
  second of Bayati is 143 or 138, and of Saba 136, against a nominal 150: the guide says the
  half-flat of Bayati tends to be lower than that of Rast. One musician reports using at least 12
  distinguishable pitches between his lowest E♭ and his highest E♮, depending on the maqam
  (Abu Shumays 2009, p. 2).
- **Hijaz's augmented second is narrower than 300 cents.** The second is higher than a tempered
  semitone and the third lower than a tempered major third: 119 and 388 in the preset "Hijaz 1"
  (a step of 269), 125 and 380 in "Hijaz 2" (a step of 255), which the preset's author describes
  as nearer to early 20th century and Turkish practice.
- **It differs by region and by decade.** The neutral third of Rast is higher in Syria than in
  Egypt, and in Egypt it fell over the 20th century (Abu Shumays 2009, pp. 3 and 12; the preset
  comments date 351 to the Egyptian 1940s and 342 to the 1960s).
- **Musicians differ.** Some keep a separate intonation for each maqam and some use the same
  pitches for several (Abu Shumays 2009, p. 14, citing Scott Marcus).

**By how much.** Computed from the engine's own tables: over the 48 degrees of the regional rows
(tonics left out), the median distance from the nominal table is 6 cents, 79% are within
10 cents, 8% are more than 15 cents away, and the largest is 25 cents (the sixth of Nahawand at
825, and the second of the early-20th-century Hijaz at 125). These rows are one musician's
tuning of one tradition, so the numbers describe those presets, not Arabic singing at large.

Other reported figures, not used in the tables:

- Touma gives the first three steps of Saba as 160, 140 and 95 cents, where the nominal table has
  150, 150 and 100 (Touma 1996, p. 45, as quoted in Wikipedia's "Arabic maqam").
- Scott Marcus is reported to put the second of an Egyptian Bayati at about 135 to 145 cents.
  This is second-hand: it comes from a 2013 post by Margo Schulter on the tuning mailing list,
  which names no publication.

No source I found measures intonation across many performers for these five maqamat. That gap is
a limit of this note.

### 2.4 Flavours in the engine

The tables are data: `packages/maqam/maqam/data/maqamat.json`, read by `maqam/specs.py` into the
contract's `MaqamSpec`. Nothing in the code assumes 50-cent steps. A table belongs to a named
flavour, and each row carries its source in the file.

| Flavour | Nahawand | Hijaz | Rast | Bayati | Saba |
|---|---|---|---|---|---|
| `nominal` | 0 200 300 500 700 800 1100 | 0 100 400 500 700 800 1000 | 0 200 350 500 700 900 1050 | 0 150 300 500 700 800 1000 | 0 150 300 400 700 800 1000 |
| `egyptian` | 0 204 291 498 702 825 1092 | 0 119 388 498 707 803 996 | 0 204 342 498 702 906 1056 | 0 143 294 498 707 792 996 | 0 136 294 386 707 792 996 |
| `syrian` | as `egyptian` | as `egyptian` | 0 204 356 498 702 906 1061 | 0 138 294 498 707 786 996 | as `egyptian` |
| `early-20c` | as `egyptian` | 0 125 380 498 707 803 996 | as `egyptian` | as `egyptian` | as `egyptian` |

- `nominal` is the roadmap's table and the default.
- `egyptian` is read from Sami Abu Shumays's tuning presets for Ableton Live 12: "Rast 1 - Egypt
  mid 20th", "Bayati 1", "Hijaz 1" and "Saba". There is no Nahawand preset. The Nahawand row is
  **assembled by me** from the preset "Rast 2 (Suznak) Egypt Mid 20th", which holds the notes of
  Nahawand on its tonic and Hijaz on its fifth: it is my reading, not a published scale.
- `syrian` has its own rows only where a preset exists ("Rast 3 - Syrian mid-20th", and "Bayati
  2", described there as typical of Lebanese and Syrian folk music). `early-20c` has only "Hijaz
  2". A maqam with no row in a flavour falls back to `egyptian`; the returned `MaqamSpec.flavour`
  then says `egyptian`, and `retune` adds a warning.
- The cents were read from the public preset pages and are quoted here as facts with their
  source; no preset file is in the repository. Those pages state no licence for the presets. If
  the project wants to rest only on its own material, ship `nominal` alone: that is one line in
  the JSON file and a decision for the team.

A regional flavour moves degrees off the 12-tone grid by up to 25 cents, so it should not be
played over a full harmonic backing (section 7).

### 2.5 What a maqam is beyond its intervals

MaqamWorld describes a maqam as a system of scales together with habitual melodic phrases, the
modulations that are possible from it, ornamentation and aesthetic convention. Three parts of
that matter here, because the engine supplies none of them:

- **Sayr**, the melodic course: where a melody in the maqam starts, which notes it dwells on, how
  it rises and how it comes home.
- **The ghammaz and the ajnas.** The melody treats the junction note of the two ajnas as a second
  centre: the fifth in Rast and Nahawand, the fourth in Bayati and Hijaz, the third in Saba. A
  Western melody leans on its third and fifth whatever it is recoloured to.
- **Modulation.** A performance moves between related ajnas and maqamat and returns.

Abu Shumays (2009) argues further that intonation itself is learned and heard through this
melodic vocabulary and not as positions on a ruler: Rast in Egypt, Syria and Turkey has different
thirds, and listeners still know it as Rast by its phrases. The consequence for this project is
direct. Getting the interval sizes right is necessary for a melody to be heard as a maqam, and it
is not sufficient.

### 2.6 Corrections to the roadmap's note

The roadmap's Phase 5 section says performed intonation differs from nominal "by roughly 10–20
cents", that Rast's third is reported at 342–356 cents and Bayati's second at 130–155, and cites
Abu Shumays's guide and MaqamWorld.

- **Rast's third at 342–356: confirmed.** These are the values of the presets "Rast 1" and "Rast
  3" in the guide's table.
- **Bayati's second at 130–155: not found in either reference.** The guide's text gives no cents
  for Bayati, and MaqamWorld gives no cents at all. What I found is 138 and 143 (the presets
  "Bayati 2" and "Bayati 1", on their own pages) and the second-hand 135–145 above. The range
  should read 135–145, with those sources.
- **"Roughly 10–20 cents": too high as a typical figure.** Against the presets the median
  difference is 6 cents and the largest 25 (section 2.3). "Up to about 25 cents, usually under
  10" is what the tables support.
- **MaqamWorld is a source for structure, not for tuning.** It supports the ajnas and the
  definition of a maqam; it has no intonation figures.

### 2.7 Sources

- Sami Abu Shumays, *A Guide to the Maqam Tuning Presets for Ableton Live 12*,
  <https://tuning.ableton.com/arabic-maqam/maqam-guide>, and the preset pages under
  <https://tuning.ableton.com/arabic-maqam/> (read December 2026). The cents of each preset are
  in its page's "Code" view.
- Sami Abu Shumays, "The Fuzzy Boundaries of Intonation in Maqam: Cognitive and Linguistic
  Approaches", paper given at the Society for Ethnomusicology conference, 2009,
  <https://maqamlessons.com/analysis/media/FuzzyBoundaries_MaqamIntonation2009.pdf>.
- MaqamWorld, <https://www.maqamworld.com/en/maqam.php> and its pages for the five maqamat.
- Habib Hassan Touma, *The Music of the Arabs*, Amadeus Press, 1996, pp. 38–39 and 45, as cited
  in <https://en.wikipedia.org/wiki/Arabic_maqam>. I did not see the book.
- Margo Schulter, post of 9 September 2013 on the tuning mailing list, archived at
  <https://yahootuninggroupsultimatebackup.github.io/tuning/topicId_106300.html>.
- M. Morise, F. Yokomori, K. Ozawa, "WORLD: a vocoder-based high-quality speech synthesis system
  for real-time applications", *IEICE Transactions on Information and Systems* E99-D(7), 2016;
  M. Morise, "Harvest: a high-performance fundamental frequency estimator from speech signals",
  Interspeech 2017; M. Morise, "CheapTrick, a spectral envelope estimator for high-quality speech
  synthesis", *Speech Communication* 67, 2015; M. Morise, "D4C, a band-aperiodicity estimator for
  high-quality speech synthesis", *Speech Communication* 84, 2016.
- A. de Cheveigné, H. Kawahara, "YIN, a fundamental frequency estimator for speech and music",
  *Journal of the Acoustical Society of America* 111(4), 2002.
- H. Wei, X. Cao, T. Dan, Y. Chen, "RMVPE: A Robust Model for Vocal Pitch Estimation in
  Polyphonic Music", Interspeech 2023, <https://arxiv.org/abs/2306.15412>.

## 3. The algorithm, step by step

`maqam.retune(vocal, sample_rate, maqam_id, tonic_hz=None, flavour="nominal", pitch=None)` runs
steps 1 to 8. `maqam.analyse` runs steps 1 to 4 once; `maqam.apply` runs steps 5 to 8 for one
maqam, so five maqamat cost one analysis.

### Step 1. Pitch (`maqam/pitch.py`)

The pitch curve comes from WORLD's **Harvest** estimator, refined by WORLD's **StoneMask**, every
5 ms, searching 65 to 1100 Hz. `maqam.extract_pitch` is the same estimator at the hop the caller
asks for (10 ms by default), and returns the contract's `PitchTrack` with the level of each
frame. It needs no model and no download. If the caller passes `pitch=`, that track is used in
place of Harvest (still refined by StoneMask against the signal).

A second estimator, **YIN**, is written in NumPy in the same file. The engine never uses it to
retune. It is there to check the result with something that shares nothing with the synthesis
(step 8), and it is what the tests and the evaluation measure with. One change from the published
YIN: the period is taken at the first dip that is nearly as deep as the deepest one, not the
first dip under a fixed threshold. In my first measurement plain YIN was off by more than 50
cents on 7% of the frames of the soprano test vocal, reading an octave high where a formant sat
on the second harmonic.

**What RMVPE would add, and what it would need.** RMVPE is a neural pitch estimator trained to
follow the singing voice in a full mix (Wei et al. 2023). Here it would matter for vocals that
still carry accompaniment, reverberation or separation artefacts, which is exactly what the
Studio's separated and converted vocals will be; Harvest and YIN assume one clean voice (added
noise is one of the hard cases of section 4.5). It would need PyTorch, which the contract counts among
the dependencies above about 200 MB, and a weights file: the official code
(<https://github.com/Dream-High/RMVPE>, Apache-2.0) ships none, and the file in common use,
`rmvpe.pt`, is 181 MB at <https://huggingface.co/lj1995/VoiceConversionWebUI> (repository licence
MIT). **Nothing was downloaded**; that needs the user's approval. No code change is needed to try
it: any tracker's output can be handed in as `pitch=`.

### Step 2. A clean cents curve (`maqam/notes.py`)

The pitch becomes cents above a fixed reference (55 Hz), with unvoiced frames marked. Three
repairs follow: holes of up to 30 ms between frames that agree in pitch are bridged, voiced
islands shorter than 30 ms are dropped, and octave slips lasting a frame or two are folded back.

### Step 3. Notes

A sung note is reached by a glide, wobbles with vibrato and drifts, so the segmenter works on a
copy of the curve smoothed with a 150 ms median filter (about one vibrato period). It cuts that
copy wherever it leaves a band of ±45 cents around the running centre, joins neighbours less than
35 cents apart, and keeps the part of each piece that stays within 30 cents of its centre if that
part lasts at least 80 ms. What is left over (glides, grace notes, runs too fast for the filter)
belongs to no note and is handled in step 6.

The **centre** of a note is the median of the unsmoothed curve over its stable part. A note with
a steady vibrato is the exception: cut anywhere but at a whole number of cycles, the median leans
toward the half cycle left over, so when a constant plus one sinusoid of 4 to 8 Hz explains at
least 70% of the note's movement, the constant of that fit is the centre.

`maqam.segment_notes` returns these notes in the contract's `Note` type. It fills `cents` when a
tonic is given and leaves `degree` empty, because a degree needs a scale; `retune` fills it.

### Step 4. Tonic and source scale (`maqam/tonic.py`)

The note centres are folded into one octave and collected in a histogram of 5-cent bins, each
note weighted by its length and spread by 20 cents. The histogram is compared, by circular
correlation, with a template of every scale the source might be in, at every possible tonic at
once: major, minor, and the five maqamat themselves. In a template the tonic weighs 1.0, the
scale's second centre (the fifth, or the maqam's ghammaz) 0.8, the third 0.6 and the other
degrees 0.5. To that is added up to 0.15 for the share of phrases that end on the candidate
tonic, the last note of the excerpt counting double. The best (scale, tonic) pair wins, and the
tonic's octave is the one that puts the middle of the melody about 350 cents above it.

The estimate carries two signs of doubt, and either one adds a warning that names the runner-up:
a **margin** (its score minus the best score of any other tonic) under 0.05, and a **score**
under 0.85, which means the melody fits no scale closely wherever the tonic is put. The second
threshold was set from the test vocals (section 4.6). `maqam.detect_tonic(pitch)` returns the
contract's `(tonic_hz, source_mode)`.

A tonic passed as `tonic_hz` replaces the detection everywhere; only the scale is then looked
for, at that tonic. Any octave of the tonic gives the same result.

### Step 5. Degree mapping (`maqam/mapping.py`)

Each note is assigned to the nearest degree of the source scale. For major and minor the five
chromatic notes between the degrees are attached to a degree too, so a raised seventh in a minor
song is still the seventh. The note's target is the same degree index in the target maqam's
table, in the same octave.

A consequence worth knowing: with the chromatic notes attached, major and minor share one
mapping. Each of the twelve semitones belongs to the same degree in both (the second is 100 or
200 cents, the third 300 or 400, and so on), so at a given tonic it makes no difference to the
audio whether the engine calls the melody major or minor. The name matters for telling the user
what was heard and for choosing the backing. What decides the result is the tonic.

What that means for the two ordinary source scales, with the nominal tables (computed from them):

| Source → target | Degrees that move (cents) |
|---|---|
| minor → Nahawand | 7th +100 |
| minor → Bayati | 2nd −50 |
| minor → Hijaz | 2nd −100, 3rd +100 |
| minor → Saba | 2nd −50, 4th −100 |
| minor → Rast | 3rd +50, 6th +100, 7th +50 |
| major → Rast | 3rd −50, 7th −50 |
| major → Nahawand | 3rd −100, 6th −100 |
| major → Hijaz | 2nd −100, 6th −100, 7th −100 |
| major → Bayati | 2nd −50, 3rd −100, 6th −100, 7th −100 |
| major → Saba | 2nd −50, 3rd −100, 4th −100, 6th −100, 7th −100 |

Over every flavour the largest move of a scale degree is 114 cents (the fourth of a major
melody going to the Egyptian Saba) and of a chromatic note 214 cents.

### Step 6. The shift curve

Every 5 ms frame gets a shift in cents.

- **Inside a note** the shift is one number: target centre minus sung centre. Because it is
  constant, the vibrato and every small movement around the centre come out as they went in. And
  because it is measured from the sung centre, a note sung 12 cents flat lands on the degree, not
  12 cents below it.
- **Between notes** the shift follows a continuous form of the same mapping: source degrees go to
  their targets and pitches in between are interpolated, applied to a copy of the curve smoothed
  over 50 ms. A slide from one degree to the next becomes a slide between their new positions.
  Nothing is snapped here, so an intonation error in an unsegmented run survives.
- The two are joined and smoothed over 40 ms so that the shift never steps.

If the largest shift anywhere is under 5 cents, the vocal is already on the maqam and is returned
untouched, with a warning that says so: a vocoder pass costs more in colour than so small a
correction gains.

### Step 7. Resynthesis (`maqam/resynth.py`)

WORLD splits the voice into its pitch curve, a smooth spectral envelope (CheapTrick) and a
measure of how noisy each band is (D4C). The engine multiplies the pitch curve by the shift and
synthesises with the envelope and the noise measure unchanged. The envelope is the shape of the
vocal tract and holds the formants, so they do not move with the notes. Input below 16 kHz is
resampled up for WORLD and back. The output is cut or padded to exactly the input's length, and
scaled down, with a warning, if it peaks above 1.

The two analysis steps are given one frame size. Left to their defaults they choose different
sizes at 24, 48 and 96 kHz, and synthesis then fails; the first full evaluation stopped on
exactly that at 48 kHz. The contract's 44.1 kHz was never affected. The test suite now runs the
pitch shift at eight sample rates from 8 to 96 kHz.

### Step 8. Checking the result

The pitch of the **output audio** is read again with YIN, and each note's centre is measured over
the same time span as before. `MaqamResult.notes_after` holds those measured centres and
`within_15_cents` is the share of them within 15 cents of their target. This is the roadmap's
pitch-histogram check, per note.

This check has a limit that matters: it shows that the resynthesis did what was asked, not that
the right thing was asked. With a wrong tonic it still reports a high share (section 4.5).

### The drone (`maqam/drone.py`)

`maqam.drone(tonic_hz, duration_s, sample_rate, maqam=spec)` returns a separate stem: the tonic
brought down to between 65 and 130 Hz, its octave, and the maqam's own fifth degree (the pure
fifth of 702 cents if no maqam is given; no fifth if the maqam has no degree between 650 and 750
cents). It is not mixed with the vocal. Contract 1.1 lists it in section 4.

### Command line

```bash
python -m maqam list [--flavour egyptian] [--json]
python -m maqam demo --out demo.wav                                   # a synthesised test vocal
python -m maqam retune in.wav --maqam rast --out out.wav [--tonic-hz 146.83] [--flavour egyptian] [--drone drone.wav] [--report notes.json]
python -m maqam report out.wav [--maqam rast] [--tonic-hz 146.83] [--json]
```

`report` prints every note's centre, the degree it is nearest to and its distance from it.

## 4. Measured results

<!-- results:start -->
**Status: interim.** `scripts/evaluate.py` has a full form (about 130 jobs: all voices, keys,
flavours, hard cases, 44.1 kHz) and a `--quick` form. Only the quick form has been run, because
the shared benchmark was still running and the contract allows nothing longer than about a minute
beside it. What follows is from
[`packages/maqam/results/quick.md`](../packages/maqam/results/quick.md) (run on 20 December 2026,
one process, one thread, 44 s) and from the test suite (70 tests, 50 s). The full run will
replace this section.

### 4.1 How the measuring is done

- **The vocals are synthesised** by `maqam/synth.py`: a glottal pulse train through the formants
  of five vowels, with vibrato (30 to 45 cents deep, 5.2 to 6.1 Hz), glides between notes (60 to
  80 ms), slow drift, jitter, breath noise and an intonation error on every note (8 cents standard
  deviation). Four voices (bass, tenor, alto, soprano) sing original test melodies written as
  scale degrees. Because the program placed every note, the time, the degree and the true pitch
  of each one are known exactly. No recording of a person is used, and no library song is
  touched.
- **Scores are taken from outside the engine** (`maqam/checks.py`). The retuned audio's pitch is
  read with YIN, over the time each note was really held (the test voice's own timing, not the
  engine's segmentation), and compared with where that degree lies in the target maqam above the
  **true** tonic. So a score includes the engine's tonic error, its segmentation and its
  resynthesis.
- **The measuring itself** was checked by scoring the untouched vocals against the pitches that
  were really sung: 100% within 15 cents on all four, median error 1.5 to 3.2 cents.

### 4.2 Acceptance: five maqamat on four vocals

Bar: at least 80% of note centres within 15 cents of the target degree. Quick subset: 16 kHz,
200 beats a minute (vocals of 5 to 9 s), tonic detected, nominal tables.

| Maqam | arch (tenor, major, 146.8 Hz) | lament (alto, minor, 204 Hz) | call (soprano, major, 270 Hz) | sway (bass, minor, 98 Hz) | Passes |
|---|---|---|---|---|---|
| Nahawand | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Hijaz | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Rast | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Bayati | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Saba | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |

- No note in any of the 20 results was more than 15 cents from its degree, so there is no failing
  case to name in this subset. The median error per vocal was 1.3 to 5.9 cents; most of it is
  the tonic's own error (+1, +2, +5 and −4 cents on the four vocals), which shifts every note by
  the same amount.
- The engine's own report (`within_15_cents`) agreed: 100% in all 20.
- Every output had exactly the input's number of samples (22 of 22 retuned vocals in the run).
- One regional flavour was tried: Rast in `egyptian` on the tenor vocal, scored against its own
  table, 100% of 23.
- The test suite runs the same 20 combinations at 190 beats a minute and asserts the 80% bar on
  each; all pass.

### 4.3 Vibrato and ornament

The movement inside each note (its vibrato, drift and scoop, with the note's own centre removed)
was compared before and after retuning, on the tenor vocal for all five maqamat: correlation
0.90 to 0.92, extent after divided by extent before 0.99 to 1.04, rms difference 6.8 to 7.5
cents. The extent is the figure that says vibrato depth is kept. The correlation is held down by
the tracker's own noise on notes this short.

### 4.4 Formants

One held vowel (tenor, "a", 155 Hz), moved 150 cents down and up. "Envelope shift" is how far
the spectral envelope slid along the frequency axis; 0 means the formants stayed.

| Move asked | Pitch moved | Envelope shift, engine | Envelope difference, engine | Envelope shift, resampling |
|---|---|---|---|---|
| −150 c | −150.2 c | +8.4 c | 0.86 dB rms | −129.6 c |
| +150 c | +150.5 c | +12.3 c | 1.10 dB rms | +140.4 c |

- The pitch moved by what was asked and the envelope by less than a tenth of that. The resampling
  column is the kind of shift that does move formants (the "chipmunk" effect), measured the same
  way, to show that the method can see it.
- Resynthesis with no pitch change at all, which is the vocoder's own colour, changed the
  envelope by 0.52 dB rms.
- The test suite checks a second voice (alto, "e", 233 Hz) with the same limits: shift under 30
  cents and difference under 3 dB for the engine, over 100 cents for resampling.
- "No audible chipmunk effect" is a listening claim. This is the measurement that stands in for
  it; nobody has listened (section 6).

### 4.5 Hard cases

Only one has been run so far.

- **Fast melisma** (alto, 140 beats a minute, to Hijaz): 25 of 26 notes could be measured; all
  25 were within 15 cents, including the 19 notes shorter than 0.15 s.
- **A wrong tonic** (bass vocal to Rast, checked separately from the quick run): with the tonic
  given a semitone too high, none of the 19 notes was within 15 cents of where it should be,
  while the engine's own report said 100%, and no warning was raised, because every note still
  fits some degree of the scale. With the tonic 50 cents too high the result was as wrong, and
  here the engine did warn: 16 of 19 notes lay more than 40 cents from any degree.
- Noise, wide vibrato, poor intonation, slow glides, other sample rates and vocals already in a
  maqam are in the full evaluation and have **not been measured yet**. The test suite covers 8000
  and 44100 Hz (the 80% bar holds at both), silence and noise-only input (returned unchanged),
  and a vocal already on the target maqam (returned untouched).

### 4.6 Tonic detection

| Vocal | True tonic | Detected | Error | Scale named | Flagged uncertain |
|---|---|---|---|---|---|
| arch, tenor, major | 146.83 Hz | right | +1 c | major, right | no |
| lament, alto, minor | 204.0 Hz | right | +2 c | minor, right | no |
| call, soprano, major | 270.0 Hz | right | +5 c | major, right | no |
| sway, bass, minor | 98.0 Hz | right | −4 c | minor, right | no |
| open, tenor, major | 155.0 Hz | **wrong**: 231.7 Hz | a fourth below the true tonic's pitch class (−504 c) | major | **yes** |

- The acceptance criterion "tonic detection correct on the test set" holds for the four
  acceptance vocals.
- **The failing case is "open"**, a melody written to be hard: it never rests on its tonic and
  ends on the fifth, and the engine takes the fifth for the tonic. Nothing in the notes says
  otherwise, so this mistake stays. What the engine can do is say that it is unsure.
- **How the warning was set.** The margin over the runner-up does not catch this case: it was
  0.25 here, larger than on two vocals the engine got right (0.15 and 0.21). The fit to the scale
  does. In a separate check on 22 short vocals (six melodies in two voices, and two melodies sung
  in each of the five maqamat) the two misses, both "open", scored 0.78 and 0.79, and the 20
  correct ones 0.92 to 1.09. The engine therefore warns below 0.85, and the warning names the
  runner-up, which for "open" is the true tonic. This threshold comes from 22 synthetic vocals
  and has not been tried on a recording.
- In that same check all ten melodies sung in a maqam were given the right tonic (within 5
  cents) and the right maqam name.
- The larger test set (every melody in every voice and two keys, 20 melodies sung in a maqam)
  is part of the full evaluation and has not been run yet.

### 4.7 Time and memory

One process, one thread, with the benchmark using the rest of the machine, so these are slow
figures. A vocal of 8.5 s at 16 kHz: `extract_pitch` 1.0 s, `analyse` 1.2 s, `apply` for one
maqam 0.2 s, `retune` with a pitch track passed in 0.4 s. The `Analysis` held 14 MB. Figures at
44.1 kHz and 15 s, which is what the Studio will use, are in the full evaluation and not
measured yet.

### 4.8 The pitch trackers

Against the pitch the test voice really had, frame by frame, on one vocal (alto, minor):

| Tracker | Median error | 95th percentile | Frames within 5 c | Frames off by more than 50 c |
|---|---|---|---|---|
| Harvest + StoneMask (WORLD) | 0.77 c | 7.1 c | 94% | 0.14% |
| YIN (NumPy) | 1.37 c | 12.9 c | 88% | 0.20% |
<!-- results:end -->

## 5. Limitations

<!-- limits:start -->
Stated plainly, most important first.

1. **It recolours intervals; it does not make a maqam.** The melody's path, its resting notes,
   its phrases and its lack of modulation are the original song's (section 2.5). The honest
   description of the output is "this melody with that maqam's step sizes". The engine also knows
   one form of each maqam: no alternative upper jins, no difference between ascending and
   descending, and a Saba that repeats at the octave when a real one does not (section 2.2).
2. **Everything was measured on synthetic voices.** A vowel synthesiser has no consonants, no
   breaths between phrases, no roughness, no room, and none of the artefacts that vocal separation
   and voice conversion leave. Real vocals will score lower than section 4, by an amount I have
   not measured. No recording was used because its notes would not be known exactly, because no
   audio may be downloaded without approval, and because No-Derivatives songs in the library may
   not be modified.
3. **A wrong tonic moves every note to the wrong place, and the engine's own score does not
   notice.** `within_15_cents` measures whether notes went where they were sent. Detection failed
   on a melody that does not rest on its tonic (section 4.6); the engine warns about that case,
   on a threshold set from synthetic vocals. A 15-second excerpt of a real song can easily be
   such a melody. The manual override is not a convenience; it is part of the method.
4. **The source scale is only named, not understood.** At a given tonic, major and minor lead to
   the same result (section 3, step 5), and a melody in a mode the engine does not know (Dorian,
   pentatonic, blues) is read as the nearest of major, minor and the five maqamat. The naming
   goes wrong in a way that matters in one case: a relative key (A minor heard as C major), which
   is a wrong tonic and is covered by point 3. A 12-tone melody mistaken for a maqam, or the
   reverse, can also misplace the few notes that lie midway between two degrees of the scale it
   was taken for.
5. **Fast melisma.** A note needs about 80 ms of stable pitch to be found. Faster notes go
   through the continuous mapping: they move to roughly the right place, but an intonation error
   in them is kept, and the depth of an ornament is stretched or squeezed where the step it lies
   on changes size. The one measurement so far is good (section 4.5) but it is on a voice that
   articulates every note cleanly, which real melisma does not.
6. **Chromatic notes are folded onto a degree.** A raised fourth and the fourth it decorates come
   out at the same pitch, because the target has seven degrees. Chromatic passing notes and blue
   notes are lost.
7. **One tonic and one scale for the whole excerpt.** A key change inside it is not handled.
8. **One voice.** Harmonies, doubled vocals or backing vocals left in the stem will confuse the
   pitch tracker. Not tested.
9. **Vocoder colour.** WORLD rebuilds the voice from a model of it, and the rebuilt voice is not
   identical even when no note moves (section 4.4). On clean synthetic vowels the change is small
   in numbers; on real voices WORLD is known for a slightly buzzy, flattened quality, more so
   with breathy or rough singing and with noise in the stem. This has not been measured or heard
   here. Each further pass adds to it, so retune once from the converted vocal and never from an
   already retuned one.
10. **Noise and leftover accompaniment.** The pitch estimator assumes a clean voice (section 3,
    step 1). Not measured yet.
11. **Range.** Pitch is searched between 65 and 1100 Hz. Lower or higher singing is not tracked.
12. **The regional flavours are one musician's presets**, not a survey of performers; the
    Egyptian Nahawand row is assembled by me (section 2.4).
13. **The backing is not retuned.** The engine works on the vocal alone; what plays under it is
    an arrangement choice (section 7).
14. **No published prior work was found, so there is no baseline.** The roadmap's search found no
    research on retuning vocals to a maqam. Two further searches of mine found pitch-correction
    work aimed at a score or the 12-tone scale ("Deep Autotuner", arXiv 2002.05511) and work on
    detecting errors in maqam singing ("Voices of the Mountains", on Kurdish maqam, arXiv
    2602.20744), which I know only from their summaries, and nothing that moves a sung melody
    from one scale onto a maqam. Two searches are not a literature review. The method here is
    original to this project and has been reviewed by no one.
<!-- limits:end -->

## 6. The listening check: needed, not done

The roadmap's acceptance list ends with a listening check by someone who knows the maqamat. **It
has not been done.** I cannot listen to audio, and a pitch measurement cannot stand in for it:
section 4 shows that the notes land where the tables say, which is a different claim from "this
sounds like Bayati".

What the listener should be asked, on real converted vocals from the Studio and not on the test
voice (which is a synthetic vowel sound and proves nothing about musical effect):

1. For each of the five maqamat: is the result recognisable as that maqam, and if not, what is
   missing (the intervals, the resting notes, the phrasing)?
2. `nominal` against `egyptian` on the same excerpt: which sounds right for Rast's third, for
   Bayati's and Saba's second, and for Hijaz's augmented second?
3. Is Saba convincing at all with a table that repeats at the octave?
4. Does the voice still sound like the same voice after retuning, and is there a metallic or
   buzzy colour on long notes?
5. Hijaz over the full backing: acceptable, or does it need the reduced backing?
6. Was the detected tonic the right home note for each excerpt?

| Date | Listener | Excerpts | Verdict per maqam | Notes |
|---|---|---|---|---|
| not done | | | | |

## 7. For Phase 6

**Installing.** `services/studio/.venv/bin/pip install -e packages/contracts -e packages/maqam`.
The package is importable as `maqam` and has `maqam.__version__`, which is what the Studio's
start-up check looks for. It needs NumPy, SciPy and pyworld; `soundfile` only for the command
line.

- pyworld has no ready-built wheel for this machine (macOS arm64, Python 3.11): pip compiled it
  from source in about 27 seconds, which needs a C++ compiler. Nothing above a few megabytes is
  downloaded.
- **Keep this package out of `services/api`.** The recognition API must not depend on SciPy
  (CLAUDE.md); the maqam engine belongs to the local Studio only.

**Calling it.**

```python
import maqam

specs = maqam.list_maqamat("nominal")                 # for the maqam picker: [m.to_dict() for m in specs]
track = maqam.extract_pitch(vocal, 44100)              # the Studio's pitch stage; keep it

analysis = maqam.analyse(vocal, 44100, pitch=track)    # once per converted vocal
result = maqam.apply(analysis, "rast")                 # once per maqam: MaqamResult
fixed = maqam.retonic(analysis, tonic_hz=146.83)       # the user corrected the tonic: no new analysis
result = maqam.apply(fixed, "rast")

result = maqam.retune(vocal, 44100, "rast", pitch=track)   # the contract's one-call form, same result
```

- Pass the vocal as mono float32 at the contract's 44.1 kHz. The result has the same length and
  rate.
- `analyse` is the slow part and `apply` the fast one (section 4.7), so cache the `Analysis` in
  memory per converted vocal while the user tries maqamat. It is not serialisable and section 4.7
  gives its size.
- Passing the pitch track you already have saves the Harvest pass.
- Unknown maqam or bad input raises `ValueError`; an unknown flavour raises `KeyError`. Both are
  the caller's mistake (HTTP 400 or 404).

**The tonic override must be in the interface.** Show `result.tonic_hz`, `result.source_mode`
and `result.tonic_detected`, and show `result.warnings` in full: contract 1.1 gives
`Performance` and `StudioJob` a `warnings` field, and the maqam warnings belong in it. Let the
user choose the home note by name; any octave of it works. A wrong tonic moves every note to the
wrong place and `within_15_cents` will not show it (section 4.5), so that number must not be
presented as "the maqam is right". It means "the notes went where the engine sent them".

**`notes_before` and `notes_after`.** They describe the same notes (same `start_s`, `end_s`,
`degree`); `notes_after` can be shorter when a note could not be measured in the result, so pair
them by `start_s`, not by position.

**Backing, drone and mixing are yours.** The engine returns a dry vocal and, on request, a dry
drone stem peaking at 0.2. Levels, loudness matching and which stems play are the mix stage's.
What the engine knows that the mix needs:

- `MaqamSpec.backing` is the roadmap's column. Treat it as true for the `nominal` flavour only:
  with a regional flavour, use the reduced backing for every maqam.
- `full` assumes the song's harmony agrees with the maqam. Nahawand over a minor-key song moves
  only the seventh; Nahawand over a **major**-key song lowers the third and the sixth by a
  semitone while the harmony stem still plays the major ones (table in section 3, step 5). When
  `result.source_mode` is `major` and the target is Nahawand or Hijaz, mute the harmony stem or
  decide by ear.
- The bass stem is not retuned and may clash on altered degrees, as the roadmap warns. The engine
  cannot retune it: it models a single voice, and its pitch search starts at 65 Hz.
- Hijaz is `full` in the data; the roadmap leaves it to the ear.

**Files of yours that need an entry.**

- `NOTICE.md`: pyworld 0.3.5 (MIT), which contains the WORLD vocoder by Masanori Morise
  (modified BSD licence); NumPy 2.4.6 (BSD-3-Clause); SciPy 1.17.1 (BSD-3-Clause); for the command
  line only, soundfile 0.14.0 (BSD-3-Clause) with its bundled libsndfile (LGPL-2.1); for tests,
  pytest 9.2.0 (MIT). And the source of the regional interval tables: Sami Abu Shumays's tuning
  presets for Ableton Live 12, quoted with attribution (section 2.4).
- README: the commands in [`packages/maqam/README.md`](../packages/maqam/README.md).
- The page that shows a maqam performance should carry the limitation in plain words: the melody
  is recoloured to the maqam's intervals; its path, phrases and modulations are the original
  song's.

**Not tested here.** Real recordings, separated or converted vocals, calls from several threads
at once, and anything together with the other phases.

## 8. Contract change requests

Written against contract **1.1**, which this branch has merged (`CONTRACT_VERSION = "1.1"`; the
package's tests and the contract package's own tests pass against it). None of these blocks
integration. `docs/STUDIO_CONTRACT.md`, `packages/contracts` and the roadmap were not edited.

**Already settled by 1.1.** The drone is in section 4 of the contract as
`maqam.drone(tonic_hz, duration_s, sample_rate, *, maqam=None, level=0.2) -> ndarray`. That is
the function here; it also accepts `fifth: bool = True` and `seed: int = 0`, which the contract
allows as further keyword options. A test checks the shape.

**Requests for a later version.**

1. **A source-scale override on `retune`. Low priority.** Proposed signature (one added keyword,
   default unchanged):

   ```python
   maqam.retune(vocal, sample_rate: int, maqam_id: str, *, tonic_hz: float | None = None,
                flavour: str = "nominal", pitch: PitchTrack | None = None,
                source_mode: str | None = None) -> MaqamResult
   ```

   `source_mode` is `"major"`, `"minor"` or one of `MAQAM_IDS`; `None` detects it. The engine
   already has this on `analyse`; `retune` does not take it today because the contract's
   signature is tested exactly. Its use is narrower than I first reported: major and minor give
   the same audio at a given tonic (section 3, step 5), so the override changes the result only
   when a 12-tone melody was taken for a maqam or a maqam melody for a 12-tone one. The tonic
   override, which the contract already has, is the one that matters.

2. **The two-step form**, so that the Studio pays for the analysis once per converted vocal and
   not once per maqam. Both exist in the package today:

   ```python
   maqam.analyse(vocal, sample_rate: int, *, tonic_hz: float | None = None,
                 pitch: PitchTrack | None = None, source_mode: str | None = None) -> Analysis
   maqam.apply(analysis: Analysis, maqam_id: str, *, flavour: str = "nominal") -> MaqamResult
   maqam.retonic(analysis: Analysis, *, tonic_hz: float | None = None,
                 source_mode: str | None = None) -> Analysis
   ```

   `Analysis` is an in-memory object of this package (not serialisable, not a contract type).
   `retune(...)` is `apply(analyse(...), ...)` and a test checks that the audio is identical.
   `retonic` gives the same analysis under another tonic or scale without taking the vocal apart
   again.

3. **`MaqamResult` does not say which flavour was used.** When the requested flavour has no row
   for a maqam the engine falls back and says so in a warning. Proposed: an optional field
   `flavour: str | None = None` on `MaqamResult`, holding the flavour actually applied.

**For the roadmap, which is the coordinator's to correct.**

4. **Bayati's second.** The roadmap's Phase 5 section gives it "at 130–155" and cites Abu
   Shumays's guide and MaqamWorld. Neither contains that range: the guide's text has no cents for
   Bayati and MaqamWorld has no cents at all. What the sources do give is 143 and 138 cents (the
   presets "Bayati 1" and "Bayati 2", on their own pages under
   <https://tuning.ableton.com/arabic-maqam/>), and about 135–145 for Egyptian Bayati attributed
   to Scott Marcus second-hand. Proposed wording: "Bayati's second at about 135–145", citing the
   two preset pages. Rast's third at 342–356 is confirmed and can stay. "Roughly 10–20 cents" for
   the distance between performed and nominal intonation is high as a typical figure: against
   the presets the median is 6 cents and the largest 25 (section 2.3).

5. **Hijaz's backing is an open choice.** The roadmap says "full backing or reduced, by ear";
   `MaqamSpec.backing` holds one value and the data says `full`. Nobody has listened. Either the
   roadmap settles it after the listening check, or the Studio is allowed to override
   `backing` per request. Until then: `full` with the `nominal` flavour, `reduced` with any
   regional flavour, where Hijaz's second and third leave the 12-tone grid by 12 to 25 cents.

## 9. Reproducing this document's numbers

```bash
cd packages/maqam
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 .venv/bin/python -m pytest -q    # the short test run
.venv/bin/python scripts/evaluate.py --jobs 4                                                         # everything in section 4
```

The evaluation is deterministic: every vocal is synthesised from a fixed seed. It writes
`results/evaluation.md`, which section 4 quotes, and `results/evaluation.json`, which holds every
row including each note that missed.
