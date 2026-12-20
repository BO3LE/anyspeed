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
- **Notes land on the maqam.** For all five maqamat on the four test vocals at 44.1 kHz, 100% of
  note centres were within 15 cents of the target degree (19 to 23 notes per vocal; the bar is
  80%). The same held with the tonic given, on a second take of each vocal, with the regional
  flavours and for vocals already sung in a maqam: 116 results in all, none below 100%.
- **Formants stay, where that can be measured.** On moves of 150 cents the spectral envelope
  moved a median of 7 cents and at most 29, against a median of 136 for a plain resampling
  shift. That covers 27 of the 40 test moves. On the other 13, mostly high voices and the vowel
  "u", the measure fails its own control and says nothing either way (section 4.4).
- **Tonic detection** was right on 60 of 68 test vocals, within 7 cents. All eight misses are one
  melody built to be hard: it ends on the fifth, and the engine takes the fifth for the tonic.
  The engine reported all eight as uncertain and none of the 60 it got right.
- **Real songs were all called uncertain, and the reason was a miscalibrated bar** (section 4.6.1).
  The fit the engine demanded had been set on test vocals sung within 8 cents of their notes; real
  singing is looser, so the bar failed on 240 of 244 library excerpts whatever the tonic. The bar
  now falls with the measured looseness of the notes: on synthetic vocals sung 25 cents out of tune,
  false alarms fell from 6 of 20 right answers to 1. On the library songs, which here reach the engine
  as whole mixes (no separation installed), the engine still calls 236 of 244 uncertain, and on
  those mixes that is the truthful answer: its tonic agrees between two halves of a song only half
  the time. The tonic can now be chosen by name on the Stage.
- **Where it loses accuracy.** Wide vibrato, an out-of-tune singer, noise at 10 dB and an 8 kHz
  sample rate brought the share of notes within 15 cents down to as low as 87%, still above the
  bar. A wrong tonic is what breaks the result: given 50 to 200 cents too high, 0% to 42% of the
  notes were right while the engine's own score still said 100% (section 4.5).
- **One fault was found by the evaluation and fixed**: the engine failed at 24, 48 and 96 kHz.
  The contract's 44.1 kHz was not affected.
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

Rast, Bayati and Saba have neutral (quarter-tone) degrees. As *source* scales they must beat the
12-tone scales by 0.03 to be chosen (`QUARTER_TONE_PRIOR`): without that they fitted most 12-tone
songs best, usually with a twin 50 cents away as the runner-up (section 4.6.1). A melody really
sung with neutral degrees still wins by far more than that.

The estimate carries three signs of doubt, and each adds a warning that names the runner-up:
a **margin** (its score minus the best score of any other tonic) under 0.05; a **score** under the
bar for this singer, which means the melody fits no scale closely wherever the tonic is put; and
less than **2 s of held notes** to go on. The bar is 0.85 for notes that sit within 10 cents of
the singer's own pitch grid and falls by 0.008 for every cent of looser singing, to no lower than
0.70. The looseness (`spread_cents`) is the length-weighted RMS distance of the note centres from
an equal grid of semitones (quarter tones for a scale with neutral degrees), the grid placed where
it fits the notes best, so a singer need not be tuned to A = 440 Hz. Until December 2026 the bar
was a fixed 0.85 (section 4.6.1). `maqam.detect_tonic(pitch)` returns the contract's
`(tonic_hz, source_mode)`.

A tonic passed as `tonic_hz` replaces the detection everywhere; only the scale is then looked
for, at that tonic. Any octave of the tonic gives the same result. `maqam.parse_tonic` reads a
tonic given by hand as Hz or as a note name (`"D"`, `"Eb"`, `"F#3"`; octave 3 when none is given),
and the command line takes `--tonic D` as well as `--tonic-hz 146.83`. The Stage offers the twelve
note names (contract 1.3, `tonic_note`).

### Step 5. Degree mapping (`maqam/mapping.py`)

Each note is assigned to the nearest degree of the source scale. For major and minor the five
chromatic notes between the degrees are attached to a degree too, so a raised seventh in a minor
song is still the seventh. The note's target is the same degree index in the target maqam's
table, in the same octave.

A consequence worth knowing: with the chromatic notes attached, major and minor share one
mapping. Each of the twelve semitones belongs to the same degree in both (the second is 100 or
200 cents, the third 300 or 400, and so on), so at a given tonic it makes no difference to the
audio whether the engine calls the melody major or minor; a test checks that the two give
identical audio. The name matters for telling the user what was heard and for choosing the
backing. What decides the result is the tonic.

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
the right thing was asked. With a wrong tonic it still reported 100% (section 4.5).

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
Everything in this section comes from one run of `scripts/evaluate.py` on 20 December 2026
(commit `b1aef50`; 140 jobs in 131 seconds on four processes of one thread each), made after the
shared benchmark had ended. [`packages/maqam/results/evaluation.md`](../packages/maqam/results/evaluation.md)
has every row and `evaluation.json` every note that missed. The test suite (81 tests, under a
minute on one thread) asserts the same bars on shorter versions of the same cases.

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
  were really sung: 100% within 15 cents on all four, median error 1.5 to 2.6 cents.

### 4.2 Acceptance: five maqamat on four vocals

Bar: at least 80% of note centres within 15 cents of the target degree. Vocals at 44.1 kHz and
120 beats a minute (12.4 to 15.9 s long), tonic detected, nominal tables.

| Maqam | arch (tenor, major, 146.8 Hz) | lament (alto, minor, 204 Hz) | call (soprano, major, 270 Hz) | sway (bass, minor, 98 Hz) | Passes |
|---|---|---|---|---|---|
| Nahawand | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Hijaz | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Rast | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Bayati | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |
| Saba | 100% of 23 | 100% of 20 | 100% of 22 | 100% of 19 | yes |

- No note in any of the 20 results was more than 15 cents from its degree, so there is no failing
  case to name here. The median error per result was 1.2 to 5.7 cents. Most of it is the tonic's
  own error (+1, +3, +5 and −4 cents on the four vocals), which shifts every note by the same
  amount: with the tonic given, the median error fell to 0.3 to 0.7 cents (20 results, all 100%).
- **A second take** of each vocal (another random seed, so other intonation errors, drift and
  breath noise): 20 results, all 100%.
- **Regional flavours**, each scored against its own table: 16 results on two vocals (the five
  Egyptian tables, Syrian Rast and Bayati, early-20th-century Hijaz), all 100%.
- **Vocals already sung in a maqam**, recoloured to the other four: 40 results (each of the five
  maqamat as the source, with the tonic detected and with it given), all 100%. The source maqam
  was named correctly every time.
- The engine's own report (`within_15_cents`) said 100% in all 116 of these results.
- Every output had exactly the input's number of samples: 176 of 176 retuned vocals in the run.

### 4.3 Vibrato and ornament

The movement inside each note (its vibrato, drift and scoop, with the note's own centre removed)
was compared before and after retuning, in the 20 acceptance results: correlation 0.96 to 0.98,
extent after divided by extent before 1.00 to 1.04, rms difference 3.8 to 5.6 cents. The extent
is the figure that says vibrato depth is kept.

### 4.4 Formants

Four voices (bass at 98 Hz, tenor at 155, alto at 233, soprano at 349), five held vowels each,
moved 50 and 150 cents down and up: 80 moves. In all 80 the pitch moved by what was asked, within
0.8 cents. "Envelope shift" is how far the spectral envelope slid along the frequency axis
against the untouched vowel; 0 means the formants stayed.

**The measure has a limit, and the evaluation tests it on every row.** An envelope can only be
read where the harmonics are, and when the pitch is close to the first formant there are too few
of them to place it. So two known answers are measured beside the engine, in the same way:

- the **control**: the same vowel sung at the new pitch by the synthesiser. Its formants did not
  move, so the right reading is 0;
- the **resampled** version: a plain speed-change shift. Its formants moved with the pitch (the
  "chipmunk" effect), so the right reading is the move itself.

A row counts as **readable** only if the measure reads the control within 20 cents and sees at
least half of the move in the resampled version. Those two thresholds are my choice.

| Move | Rows readable | Envelope shift, engine: median, largest | Envelope difference, engine: median, largest | Envelope shift, control: median | Envelope shift, resampled: median |
|---|---|---|---|---|---|
| 150 cents | 27 of 40 | 7.2 c, 28.7 c | 0.75 dB, 1.89 dB | 4.5 c | 135.7 c |
| 50 cents | 33 of 40 | 6.7 c, 47.5 c | 0.69 dB, 1.71 dB | 5.4 c | 44.9 c |

- **On the readable 150-cent moves the formants stayed.** All 27 envelopes moved less than 30
  cents and 25 of them less than 15, where resampling moved them a median of 136.
- **Failing cases among the readable rows.** The envelope moved more than 30 cents twice, both on
  moves of 50 cents up: the tenor's "u" (47.5 cents, as much as the resampled version's 41.6) and
  the soprano's "e" (31.4). On the tenor's "u" the first formant (320 Hz) lies almost on the
  second harmonic (310 Hz); my reading, not verified, is that the rebuilt envelope follows that
  harmonic. The same vowel is the worst case of resynthesis with no pitch change at all (an
  envelope shift of 27 cents).
- **Where the measure cannot judge.** 13 of the 40 moves of 150 cents are not readable: the
  tenor's "i", "o" and "u", the alto's "o" and "u", and the soprano's "e", "i", "o" and "u". On
  those the control itself read up to 68 cents and the engine up to 92. Such a reading is evidence
  neither that the formants moved nor that they stayed. By voice, the readable 150-cent moves
  were 10 of 10 for the bass, 8 for the alto, 5 for the tenor and 4 for the soprano: the higher
  the voice, the less this measurement can say. Seven of the 50-cent moves are not readable
  either.
- Over all 40 moves of 150 cents, readable or not, the engine's reading was a median of 10.5
  cents and at most 92.2.
- Resynthesis with no pitch change (20 vowels), which is the vocoder's own colour, changed the
  envelope by a median of 0.60 dB rms and at most 1.64 dB.
- "No audible chipmunk effect" is a listening claim. This measurement stands in for it on low and
  middle voices only, and nobody has listened (section 6).

### 4.5 Hard cases

Cases outside the acceptance set, each recoloured to Rast, Hijaz and Saba. Low scores here are
the engine's limits.

| Case | Voice | Notes within 15 cents: Rast, Hijaz, Saba | Engine's own report | What happened |
|---|---|---|---|---|
| Fast melisma, 100 beats a minute | alto | 100%, 100%, 100% of 26 | 100% | |
| Fast melisma, 140 beats a minute | alto | 100%, 100%, 100% of 25 | 100% | 19 of the notes are shorter than 0.15 s; 1 of 26 could not be read |
| Fast melisma, 180 beats a minute | alto | 100%, 100%, 100% of 6 | 91% | **only 6 of 26 notes could be read from outside** |
| Wide vibrato (80 cents at 5 Hz) | tenor | 100%, 90%, 100% of 20 | 100% | two notes 16 and 21 cents off |
| Slow wide vibrato (60 cents at 4 Hz) | alto | 96%, 91%, 96% of 23 | 100% | notes 16 to 24 cents off |
| Singer out of tune (25-cent errors) | tenor | 87%, 87%, 87% of 23 | 100% | tonic found 12 cents flat; one note sent to a neighbouring degree |
| Singer badly out of tune (40-cent errors) | alto | 90%, 90%, 90% of 20 | 100% | two notes sent to the wrong degree; tonic 8 cents flat and flagged uncertain |
| Slow glides (180 ms) | tenor | 100%, 100%, 100% of 19 | 100% | |
| White noise at 30 dB and at 20 dB | soprano | 100%, 100%, 100% of 22 | 100% | |
| White noise at 10 dB | soprano | 95%, 95%, 100% of 20 | 100% | 2 of 22 notes had no readable pitch |
| Sample rate 8 kHz | alto | 95%, 95%, 100% of 19 | 95%, 95%, 100% | one note about 20 cents off |
| Sample rates 16, 22.05 and 48 kHz | alto | 100%, 100%, 100% of 19 | 100% | |
| Melody that ends on the fifth, tonic detected | tenor | 70%, 70%, 70% of 10 | 100% | tonic a fourth off; warning raised |
| The same melody, tonic given | tenor | 100%, 100%, 100% of 10 | 100% | |
| Tonic given 50 cents too high | bass | 0%, 0%, 0% of 19 | 100% | warning raised: 18 of 19 notes far from any degree |
| Tonic given 100 cents too high | bass | 0%, 21%, 21% of 19 | 100% | **no warning** |
| Tonic given 200 cents too high | bass | 37%, 42%, 26% of 19 | 100% | warning raised: 4 of 19 notes far from any degree |

- **Everything except a wrong tonic stayed above the 80% bar.** The lowest was the out-of-tune
  singer at 87%.
- **A wrong tonic breaks the result and the engine's own score does not show it.** It stayed at
  100% in all nine results with a wrong tonic given. A warning came at 50 and 200 cents, where
  notes fall between the degrees of every scale, and not at a semitone, where each note still
  fits some degree. When the detector itself put the tonic a fourth off, 7 of 10 notes were still
  right, because most degrees are shared and do not move; the other 3 were 46 to 104 cents off.
- **The engine's own score is the more optimistic of the two.** With vibrato and with out-of-tune
  singing it said 100% where the outside measurement said 87% to 96%. It checks each note against
  where the engine sent it, so a note taken for the wrong degree still counts as right.
- **Out-of-tune singing.** A note sung nearer to the neighbouring degree than to its own is taken
  for the neighbour and sent to the wrong place: one note of 23 with 25-cent errors, two of 20
  with 40-cent errors, ending 91 to 292 cents from where they belonged. The engine warned in both
  cases that notes lay far from any degree.
- **Fast melisma is only partly measured.** At 140 beats a minute the 19 short notes were all
  within 15 cents. At 180 the outside measure could read only the 6 longer notes; about the 20
  fastest it says nothing, and the engine's own report for that vocal was 91%.
- **Noise** down to 20 dB changed nothing that was measured. At 10 dB two notes lost their pitch
  and one more missed by 15 to 17 cents. White noise is not what a separated vocal carries:
  leftover instruments have pitch of their own, and that has not been tested.
- **The 48 kHz case is where the first full run stopped** with an error (section 3, step 7). It
  is fixed, and the row above is from the run after the fix.
- The test suite also covers silence and noise-only input (returned unchanged) and a vocal
  already on the target maqam (returned untouched).

### 4.6 Tonic detection

"Right" means within 25 cents of the true tonic's note, in any octave. The octave was right every
time the note was.

| Test set | Vocals | Tonic right | Largest error where right | Scale named right | Reported as uncertain |
|---|---|---|---|---|---|
| Major and minor: six melodies, four voices, two keys each | 48 | 40 | 6.2 c | 47 | 8, all of them misses |
| Sung in a maqam: five maqamat, four vocals each | 20 | 20 | 5.7 c | 20 | 0 |

- The acceptance criterion "tonic detection correct on the test set" holds for the four
  acceptance vocals, for five of the six melodies in every voice and key, and for all 20 vocals
  sung in a maqam.
- **It fails on the sixth melody, "open", in all eight of its versions**, each time by a fourth
  (497 to 506 cents). The melody was written to be hard: it never rests on its tonic and ends on
  the fifth, and the engine takes the fifth for the tonic. Nothing in the notes says otherwise,
  so this mistake stays. What the engine can do is say that it is unsure.
- **How the warning was set, and how it did.** The margin over the runner-up cannot catch this
  case: it was 0.24 to 0.26 on the eight misses and 0.09 to 0.53 on the vocals the engine got
  right. The fit to the scale does. In an earlier check on 22 short vocals the two misses scored
  0.78 and 0.79 and the 20 correct ones 0.92 to 1.09, so the engine warns below 0.85 and names
  the runner-up. In this run the eight misses scored 0.79 to 0.80 and the 60 correct vocals 0.94
  to 1.10: all eight were reported as uncertain, and none of the 60.
- **This is not an independent test of the threshold**, which was chosen on vocals of the same
  kind, and it has not been tried on a recording. One false alarm appeared among the hard cases:
  the singer 40 cents out of tune was reported as uncertain although the tonic was right.

### 4.6.1 Real songs: why every one was called uncertain, and what changed

Measured with `packages/maqam/scripts/tonic_eval.py` on 20 December 2026, on a Windows laptop; the
tables are `packages/maqam/results/tonic-before.md` and `tonic-after.md`, both made from the same
cached pitch curves, so they differ only in the detector.

**Reproduced.** 122 library songs whose licence allows changes and that the Studio's table says are
sung, two 15-second windows each where the preview allows (244 windows). As the Studio does on
this machine, where Demucs is not installed, the whole mix went to the engine. Before the change it
called the tonic uncertain on **240 of 244 windows**. All 240 failed the fit bar of 0.85 (70 were also
close calls): the
library's scores were 0.50, 0.68 and 0.79 at the 10th, 50th and 90th percentile.

**Root cause.** The bar was an absolute correlation between the notes' pitch histogram and a scale
template, set on synthetic vocals whose notes lie within about 8 cents of the scale. The correlation
falls with the width of the histogram's peaks, and those widen with every source of looseness a real
recording has: intonation (a singer's notes spread 15 to 30 cents), vibrato centred imperfectly,
leftover instruments. So a real vocal could fail the bar with its tonic right: on synthetic vocals
sung 25 cents out of tune, 6 of the 20 right answers were called uncertain. The bar measured how
clean the recording was, not whether the tonic was right. A second, smaller cause: the quarter-tone
templates (Rast, Bayati, Saba) are allowed as source scales and fitted a smeared 12-tone histogram
better than major or minor did: 182 of 244 windows were named a maqam (Hijaz and Nahawand included),
and the runner-up was often the same scale 50 cents away, which also triggers the margin warning.
Three other suspects were checked and cleared: the histogram (5-cent bins, octave folding and the
cents arithmetic are exact, and the tonic test vocals are found within 7 cents), the reference pitch
(the templates slide continuously, so a song tuned away from A = 440 Hz is no harder), and octave
errors of the tracker (folded away by construction).

**Fix.** The bar now falls with the measured spread of the notes (section 3, step 4); quarter-tone
source scales need to win by 0.03; and too little held-note time is a reason to doubt of its own.

**Results on vocals whose tonic is known** (synthetic; "realistic" adds the faults named; the
accompaniment is a block-chord progression in the melody's key):

| Vocals | n | Right, before → after | Called uncertain though right, before → after | Called sure though wrong, before → after |
|---|---|---|---|---|
| clean, major and minor | 48 | 40 → 40 | 0 → 0 | 0 → 0 |
| clean, sung in a maqam (scale named right 20 → 20) | 20 | 20 → 20 | 0 → 0 | 0 → 0 |
| sung 25 cents out of tune | 24 | 20 → 20 | 6 → 1 | 0 → 0 |
| accompaniment leaking in at −20 dB | 24 | 20 → 20 | 0 → 0 | 0 → 0 |
| out of tune and leaking | 24 | 19 → 19 | 6 → 2 | 1 → 1 |
| accompaniment at the vocal's level (not separated) | 24 | 5 → 7 | 4 → 4 | 0 → 2 |

Every miss in the first five rows is the melody that ends on its fifth (section 4.6), and every one of
them is still called uncertain. On the unseparated vocals the detector is mostly wrong before and
after; there the change bought two right answers and two confident wrong ones.

**Results on the library songs** (no true tonic; whole mixes):

| | Before | After |
|---|---|---|
| windows called uncertain | 240 of 244 | 236 of 244 |
| windows whose source scale was named a maqam | 182 | 150 |
| songs whose two windows give the same tonic | 60 of 122 | 61 of 122 |
| agreement with a key read from the mix's spectrum (on the 59 songs where that key is itself stable) | 39 of 118 windows | 41 of 118 |

**What this says, honestly.** On whole mixes the engine is not reliable, before or after: its tonic
agrees between the two halves of a song about half the time, and with an independent key estimate a
third of the time (chance is one in twelve). Calling those uncertain is right, and the change
does not hide it. The reference key is weak too (stable across windows for only 59 of 122 songs), so
none of the library numbers is an accuracy. What the change fixes is that a correct tonic on a real,
loosely sung vocal is no longer flagged for being loose. Whether separated vocals now pass as they
should could not be measured here, because Demucs is not installed on this machine; the synthetic
"leak −20 dB" row is the stand-in for them. Until it is measured, the manual tonic is the way out:
the Stage offers the twelve note names.

### 4.7 Time and memory

One thread each, at 44.1 kHz, on the four acceptance vocals (12.4 to 15.9 s). The four were timed
side by side, one process each, on an Apple arm64 machine with 14 cores.

| Step | Seconds |
|---|---|
| `extract_pitch` | 1.1 to 1.3 |
| `analyse` (pitch, notes, tonic, WORLD analysis) | 2.0 to 2.4 |
| `apply`, one maqam | 0.2 to 0.4 |
| `retune` with a pitch track passed in | 1.2 to 1.5 |

An `Analysis` held 43 to 55 MB. One analysis and five maqamat came to about 4 seconds for the
longest vocal (2.44 s and five times 0.32 s).

### 4.8 The pitch trackers

Against the pitch the test voice really had, frame by frame, on the four acceptance vocals:

| Tracker | Median error | 95th percentile | Frames within 5 c | Frames off by more than 50 c |
|---|---|---|---|---|
| Harvest + StoneMask (WORLD) | 0.9 to 1.1 c | 4.2 to 9.0 c | 90% to 96% | 0.07% to 0.12% |
| YIN (NumPy) | 1.3 to 2.0 c | 7.0 to 9.9 c | 83% to 92% | 0.16% to 0.65% |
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
3. **A wrong tonic sends notes to the wrong places, and the engine's own score does not
   notice.** With the tonic 50 to 200 cents off, 0% to 42% of the notes were right while
   `within_15_cents` said 100% (section 4.5). Detection failed on every version of a melody that
   does not rest on its tonic (section 4.6); the engine warned each time, on a threshold set from
   synthetic vocals of the same kind. A 15-second excerpt of a real song can easily be such a
   melody. The manual override is not a convenience; it is part of the method.
   **On a whole mix (no separation) the detected tonic is close to a guess**: 7 of 24 right on
   synthetic vocals with accompaniment at their own level, and on library songs it agrees between
   two halves of a song half the time (section 4.6.1). The engine says so on almost every such song.
   The confidence bar is calibrated on synthetic vocals; on separated real vocals it is unmeasured.
4. **The source scale is only named, not understood.** At a given tonic, major and minor lead to
   the same result (section 3, step 5), and a melody in a mode the engine does not know (Dorian,
   pentatonic, blues) is read as the nearest of major, minor and the five maqamat. The naming
   goes wrong in a way that matters in one case: a relative key (A minor heard as C major), which
   is a wrong tonic and is covered by point 3. A 12-tone melody mistaken for a maqam, or the
   reverse, can also misplace the few notes that lie midway between two degrees of the scale it
   was taken for.
5. **Formant preservation is shown for low and middle voices only.** For 13 of the 40 test moves
   of 150 cents, most of them soprano vowels and the vowel "u", the measurement cannot tell
   formants that stayed from formants that moved (section 4.4). Where it can, they stayed on the
   150-cent moves, but on two 50-cent moves the envelope shifted by 31 and 48 cents.
6. **Out-of-tune notes can be taken for the wrong degree.** A note sung closer to the
   neighbouring degree is sent to that neighbour's place: one note in 23 with 25-cent errors, two
   in 20 with 40-cent errors (section 4.5). The engine corrects towards the scale it believes
   in; it cannot know what the singer meant.
7. **Fast melisma.** A note needs about 80 ms of stable pitch to be found. Faster notes go
   through the continuous mapping: they move to roughly the right place, but an intonation error
   in them is kept, and the depth of an ornament is stretched or squeezed where the step it lies
   on changes size. At 140 beats a minute the short notes all landed; at 180 they could not be
   read from outside, so nothing is known about them (section 4.5). And the test voice
   articulates every note cleanly, which real melisma does not.
8. **Chromatic notes are folded onto a degree.** A raised fourth and the fourth it decorates come
   out at the same pitch, because the target has seven degrees. Chromatic passing notes and blue
   notes are lost.
9. **One tonic and one scale for the whole excerpt.** A key change inside it is not handled.
10. **One voice.** Harmonies, doubled vocals or backing vocals left in the stem will confuse the
    pitch tracker. Not tested.
11. **Vocoder colour.** WORLD rebuilds the voice from a model of it, and the rebuilt voice is not
    identical even when no note moves (section 4.4). On clean synthetic vowels the change is small
    in numbers; on real voices WORLD is known for a slightly buzzy, flattened quality, more so
    with breathy or rough singing and with noise in the stem. That has not been measured on a
    real voice or heard here. Each further pass adds to it, so retune once from the converted
    vocal and never from an already retuned one.
12. **Noise and leftover accompaniment.** The pitch estimator assumes a clean voice (section 3,
    step 1). White noise cost little down to 10 dB (section 4.5). Leftover instruments, which
    have pitch of their own, were not tested.
13. **Range.** Pitch is searched between 65 and 1100 Hz. Lower or higher singing is not tracked.
14. **The regional flavours are one musician's presets**, not a survey of performers; the
    Egyptian Nahawand row is assembled by me (section 2.4).
15. **The backing is not retuned.** The engine works on the vocal alone; what plays under it is
    an arrangement choice (section 7).
16. **No published prior work was found, so there is no baseline.** The roadmap's search found no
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

Samples and a rating form are now in [LISTENING_EVAL.md](LISTENING_EVAL.md): three licence-cleared
library songs in Rast, Bayati and Hijaz, made with the local voice only. The ratings are still to
be collected.

1. For each of the five maqamat: is the result recognisable as that maqam, and if not, what is
   missing (the intervals, the resting notes, the phrasing)?
2. `nominal` against `egyptian` on the same excerpt: which sounds right for Rast's third, for
   Bayati's and Saba's second, and for Hijaz's augmented second?
3. Is Saba convincing at all with a table that repeats at the octave?
4. Does the voice still sound like the same voice after retuning, and is there a metallic or
   buzzy colour on long notes? Listen most closely to high voices and to closed vowels ("oo",
   "ee"), where the measurement could not judge (section 4.4).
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
  rate. Other rates from 8 to 96 kHz work too; whole retunes were measured at 8, 16, 22.05, 44.1
  and 48 kHz (section 4.5).
- `analyse` is the slow part and `apply` the fast one (section 4.7), so cache the `Analysis` in
  memory per converted vocal while the user tries maqamat. It is not serialisable and section 4.7
  gives its size.
- Passing the pitch track you already have saves the Harvest pass.
- Unknown maqam or bad input raises `ValueError`; an unknown flavour raises `KeyError`. Both are
  the caller's mistake (HTTP 400 or 404).

**The tonic override must be in the interface.** Show `result.tonic_hz`, `result.source_mode`
and `result.tonic_detected`, and show `result.warnings` in full: contract 1.1 gives
`Performance` and `StudioJob` a `warnings` field, and the maqam warnings belong in it. Let the
user choose the home note by name; any octave of it works. (Done in contract 1.3: the Stage's
tonic list sends `tonic_note`, and the Studio turns it into Hz.) A wrong tonic sends notes to the wrong
places and `within_15_cents` will not show it: it said 100% with as few as none of the notes right
(section 4.5). That number must not be presented as "the maqam is right". It means "the notes went
where the engine sent them".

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

The evaluation is deterministic apart from its timings: every vocal is synthesised from a fixed
seed. It took 131 seconds on four processes. It writes `results/evaluation.md`, which section 4
quotes, and `results/evaluation.json`, which holds every row including each note that missed.
`scripts/evaluate.py --quick` is a subset of 14 jobs that runs in under a minute on one thread
and writes `results/quick.md`.

Section 4.6.1 comes from `scripts/tonic_eval.py --label after` (and `--label before` on the old
detector), run with the Studio's interpreter because it reads the Studio's licence check and its
table of sung windows. It keeps the pitch curves in `out/tonic-cache/` (git-ignored); the first run
took about 15 minutes on three processes, later ones a few seconds. The listening samples come from
`scripts/listening_samples.py` (about 5 minutes).
