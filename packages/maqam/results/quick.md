# Maqam engine: measured results

Written by `scripts/evaluate.py --quick` on 2026-12-20 02:49 +03; do not edit by hand.

- commit `b1aef50`, Python 3.11.18, NumPy 2.4.6, SciPy 1.17.1, pyworld 0.3.5
- Darwin 25.5.0 arm64, 14 cores; 1 process(es), one thread each; 33 s in all
- every vocal is synthesised by `maqam.synth` (a glottal pulse through vowel formants, with vibrato, glides, drift and intonation error), so each note's time and pitch are known exactly; no recording of a person is used
- 'within 15 c' is the share of sung notes whose centre, read from the retuned audio with YIN over the time the note was really held, lies within 15 cents of the target maqam's degree

## 1. Acceptance: four vocals on each maqam

Quick subset: the same four vocals at 16000 Hz and 200 beats a minute (5 to 9 s each), tonic detected, nominal tables. The bar is 80% of note centres within 15 cents.

| maqam | arch (arch-major-tenor-146.8Hz) | lament (lament-minor-alto-204.0Hz) | call (call-major-soprano-270.0Hz) | sway (sway-minor-bass-98.0Hz) | all four at 80% or more |
|---|---|---|---|---|---|
| nahawand | 100% (23/23 notes) | 100% (20/20 notes) | 100% (22/22 notes) | 100% (19/19 notes) | yes |
| hijaz | 100% (23/23 notes) | 100% (20/20 notes) | 100% (22/22 notes) | 100% (19/19 notes) | yes |
| rast | 100% (23/23 notes) | 100% (20/20 notes) | 100% (22/22 notes) | 100% (19/19 notes) | yes |
| bayati | 100% (23/23 notes) | 100% (20/20 notes) | 100% (22/22 notes) | 100% (19/19 notes) | yes |
| saba | 100% (23/23 notes) | 100% (20/20 notes) | 100% (22/22 notes) | 100% (19/19 notes) | yes |

Each row of the same run in full:

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| arch | arch-major-tenor-146.8Hz | +1 c, major | nahawand (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | hijaz (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | rast (nominal) | 23/23 | 100% | 100% | 1.4 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | bayati (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | saba (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | nahawand (nominal) | 20/20 | 100% | 100% | 2.1 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | hijaz (nominal) | 20/20 | 100% | 100% | 2.1 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | rast (nominal) | 20/20 | 100% | 100% | 2.1 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | bayati (nominal) | 20/20 | 100% | 100% | 2.1 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | saba (nominal) | 20/20 | 100% | 100% | 2.2 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | nahawand (nominal) | 22/22 | 100% | 100% | 5.8 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | hijaz (nominal) | 22/22 | 100% | 100% | 5.8 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | rast (nominal) | 22/22 | 100% | 100% | 5.9 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | bayati (nominal) | 22/22 | 100% | 100% | 5.8 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | saba (nominal) | 22/22 | 100% | 100% | 5.7 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | nahawand (nominal) | 19/19 | 100% | 100% | 4.2 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 4.1 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | rast (nominal) | 19/19 | 100% | 100% | 4.2 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | bayati (nominal) | 19/19 | 100% | 100% | 4.1 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | saba (nominal) | 19/19 | 100% | 100% | 4.0 | none |

Vibrato and ornament kept (movement inside each note, before against after, both read with the WORLD tracker):

| vocal | target | correlation | extent after / before | rms difference (c) |
|---|---|---|---|---|
| arch-major-tenor-146.8Hz | nahawand | 0.914 | 1.009 | 7.0 |
| arch-major-tenor-146.8Hz | hijaz | 0.912 | 1.040 | 7.2 |
| arch-major-tenor-146.8Hz | rast | 0.917 | 1.000 | 6.8 |
| arch-major-tenor-146.8Hz | bayati | 0.899 | 0.999 | 7.5 |
| arch-major-tenor-146.8Hz | saba | 0.910 | 0.987 | 7.1 |

How exact the measuring is: the untouched vocals scored against the centres that were really sung give 100% within 15 c (median 1.5 c), 100% within 15 c (median 3.2 c), 100% within 15 c (median 2.6 c), 100% within 15 c (median 1.9 c).

## 4. Regional flavours

Each result is scored against its own flavour's table.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| arch | arch-major-tenor-146.8Hz | +1 c, major | rast (egyptian) | 23/23 | 100% | 100% | 1.4 | none |

## 5. Hard cases

Named cases outside the acceptance set. Low scores here are the engine's limits, not test failures.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| melisma at 140 bpm | melisma-minor-alto-220.0Hz | -0 c, minor | hijaz (nominal) | 25/26 | 100% | 100% | 1.1 | none |

Melisma by note length (short: under 0.15 s; medium: 0.15 to 0.30 s; long: 0.30 s or more):

| case | target | short notes | medium notes | long notes |
|---|---|---|---|---|
| melisma at 140 bpm | hijaz | 100% of 19 | 100% of 2 | 100% of 4 |

## 7. Tonic detection: major and minor melodies

5 vocals. Tonic on the right note (within 25 cents, any octave): **4/5**. Right octave as well: 4/5. Source scale named correctly: 5/5. Median size of the tonic error where the note is right: 3.1 cents.

| melody | vocals | tonic right | octave right | scale named right | flagged uncertain |
|---|---|---|---|---|---|
| arch | 1 | 1 | 1 | 1 | 0 |
| lament | 1 | 1 | 1 | 1 | 0 |
| call | 1 | 1 | 1 | 1 | 0 |
| sway | 1 | 1 | 1 | 1 | 0 |
| open | 1 | 0 | 0 | 1 | 1 |

Vocals whose tonic was put on the wrong note:

| vocal | true tonic (Hz) | detected (Hz) | error (c) | true scale | detected scale | flagged uncertain |
|---|---|---|---|---|---|---|
| open-major-tenor-155.0Hz | 155.00 | 231.74 | -503.7 | major | major | yes |

## 9. Formants

One held vowel per row. 'Envelope shift' is how far the spectral envelope slid along the frequency axis against the untouched vowel (0 means the formants stayed); 'difference' is the rms difference between the two envelopes in dB after matching their level.

Two known answers are measured beside the engine, the same way. The **control** is the same vowel sung at the new pitch by the synthesiser: its formants did not move, so the right reading is 0. The **resampled** version is a plain speed-change shift: its formants moved with the pitch, so the right reading is the move itself. An envelope can only be read where the harmonics are, and when the pitch is close to the first formant there are too few of them. A row is therefore marked **readable** only if the measure reads the control within 20 cents and at least 50% of the move on the resampled version. On the other rows the measure says nothing reliable about the engine, in either direction.

| voice | vowel | pitch (Hz) | asked (c) | pitch moved (c) | envelope shift, engine (c) | difference, engine (dB) | envelope shift, control (c) | envelope shift, resampled (c) | readable |
|---|---|---|---|---|---|---|---|---|---|
| tenor | a | 155 | -150 | -150.2 | +8.4 | 0.86 | -5.3 | -129.6 | yes |
| tenor | a | 155 | +150 | +150.5 | +12.3 | 1.10 | -4.4 | +140.4 | yes |

- moves of 150 cents: 2 of 2 rows readable. In those, the envelope shift with the engine was median 10.3 c, largest 12.3 c (control: median 4.9 c; resampled: median 135.0 c), and the difference median 0.98 dB, largest 1.10 dB. Over all 2 rows regardless: engine median 10.3 c, largest 12.3 c.
- resynthesis with no pitch change at all (1 cases), which is the vocoder's own colour: difference median 0.52 dB, largest 0.52 dB; envelope shift median 4.7 c, largest 4.7 c

## 10. The pitch trackers

Against the pitch the test voice really had, frame by frame.

| vocal | tracker | median error (c) | 95th percentile (c) | frames within 5 c | frames off by more than 50 c | voiced frames found |
|---|---|---|---|---|---|---|
| lament-minor-alto-204.0Hz | Harvest + StoneMask (WORLD) | 0.77 | 7.1 | 94% | 0.14% | 100% |
| lament-minor-alto-204.0Hz | YIN (NumPy) | 1.37 | 12.9 | 88% | 0.20% | 100% |

## 11. Time taken

One process, one thread, on the machine named above.

| vocal | length (s) | extract_pitch (s) | analyse (s) | apply, one maqam (s) | retune with a pitch track passed in (s) | memory an Analysis holds (MB) |
|---|---|---|---|---|---|---|
| call-major-soprano-270.0Hz | 8.5 | 0.73 | 0.86 | 0.12 | 0.28 | 14 |

## 12. Length

Output length equal to input length, sample for sample: 22 of 22 retuned vocals.

