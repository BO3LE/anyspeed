# Maqam engine: measured results

Written by `scripts/evaluate.py` on 2026-12-20 02:48 +03; do not edit by hand.

- commit `b1aef50`, Python 3.11.18, NumPy 2.4.6, SciPy 1.17.1, pyworld 0.3.5
- Darwin 25.5.0 arm64, 14 cores; 4 process(es), one thread each; 131 s in all
- every vocal is synthesised by `maqam.synth` (a glottal pulse through vowel formants, with vibrato, glides, drift and intonation error), so each note's time and pitch are known exactly; no recording of a person is used
- 'within 15 c' is the share of sung notes whose centre, read from the retuned audio with YIN over the time the note was really held, lies within 15 cents of the target maqam's degree

## 1. Acceptance: four vocals on each maqam

Vocals at 44100 Hz and 120 beats a minute, tonic detected, nominal tables. The bar is 80% of note centres within 15 cents.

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
| arch | arch-major-tenor-146.8Hz | +1 c, major | nahawand (nominal) | 23/23 | 100% | 100% | 1.2 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | hijaz (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | rast (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | bayati (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | saba (nominal) | 23/23 | 100% | 100% | 1.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | nahawand (nominal) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | hijaz (nominal) | 20/20 | 100% | 100% | 3.2 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | rast (nominal) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | bayati (nominal) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | saba (nominal) | 20/20 | 100% | 100% | 3.3 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | nahawand (nominal) | 22/22 | 100% | 100% | 5.7 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | hijaz (nominal) | 22/22 | 100% | 100% | 5.6 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | rast (nominal) | 22/22 | 100% | 100% | 5.6 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | bayati (nominal) | 22/22 | 100% | 100% | 5.6 | none |
| call | call-major-soprano-270.0Hz | +5 c, major | saba (nominal) | 22/22 | 100% | 100% | 5.6 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | nahawand (nominal) | 19/19 | 100% | 100% | 4.3 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 4.2 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | rast (nominal) | 19/19 | 100% | 100% | 4.3 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | bayati (nominal) | 19/19 | 100% | 100% | 4.2 | none |
| sway | sway-minor-bass-98.0Hz | -4 c, minor | saba (nominal) | 19/19 | 100% | 100% | 4.2 | none |

Vibrato and ornament kept (movement inside each note, before against after, both read with the WORLD tracker):

| vocal | target | correlation | extent after / before | rms difference (c) |
|---|---|---|---|---|
| arch-major-tenor-146.8Hz | nahawand | 0.971 | 0.998 | 5.2 |
| arch-major-tenor-146.8Hz | hijaz | 0.966 | 1.008 | 5.6 |
| arch-major-tenor-146.8Hz | rast | 0.974 | 0.998 | 5.0 |
| arch-major-tenor-146.8Hz | bayati | 0.967 | 1.002 | 5.5 |
| arch-major-tenor-146.8Hz | saba | 0.968 | 1.001 | 5.5 |
| lament-minor-alto-204.0Hz | nahawand | 0.978 | 1.011 | 3.9 |
| lament-minor-alto-204.0Hz | hijaz | 0.972 | 1.024 | 4.5 |
| lament-minor-alto-204.0Hz | rast | 0.979 | 1.016 | 3.8 |
| lament-minor-alto-204.0Hz | bayati | 0.979 | 1.012 | 3.8 |
| lament-minor-alto-204.0Hz | saba | 0.972 | 1.019 | 4.4 |
| call-major-soprano-270.0Hz | nahawand | 0.984 | 1.016 | 4.3 |
| call-major-soprano-270.0Hz | hijaz | 0.982 | 1.020 | 4.5 |
| call-major-soprano-270.0Hz | rast | 0.982 | 1.022 | 4.5 |
| call-major-soprano-270.0Hz | bayati | 0.984 | 1.017 | 4.2 |
| call-major-soprano-270.0Hz | saba | 0.982 | 1.014 | 4.4 |
| sway-minor-bass-98.0Hz | nahawand | 0.964 | 1.016 | 4.3 |
| sway-minor-bass-98.0Hz | hijaz | 0.956 | 1.040 | 4.8 |
| sway-minor-bass-98.0Hz | rast | 0.971 | 1.015 | 3.9 |
| sway-minor-bass-98.0Hz | bayati | 0.970 | 1.011 | 3.9 |
| sway-minor-bass-98.0Hz | saba | 0.970 | 1.011 | 3.9 |

How exact the measuring is: the untouched vocals scored against the centres that were really sung give 100% within 15 c (median 1.5 c), 100% within 15 c (median 2.2 c), 100% within 15 c (median 2.6 c), 100% within 15 c (median 2.2 c).

## 2. The same with the tonic given

The four vocals again, with `tonic_hz` passed in.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| arch | arch-major-tenor-146.8Hz | given | nahawand (nominal) | 23/23 | 100% | 100% | 0.4 | none |
| arch | arch-major-tenor-146.8Hz | given | hijaz (nominal) | 23/23 | 100% | 100% | 0.3 | none |
| arch | arch-major-tenor-146.8Hz | given | rast (nominal) | 23/23 | 100% | 100% | 0.4 | none |
| arch | arch-major-tenor-146.8Hz | given | bayati (nominal) | 23/23 | 100% | 100% | 0.3 | none |
| arch | arch-major-tenor-146.8Hz | given | saba (nominal) | 23/23 | 100% | 100% | 0.3 | none |
| lament | lament-minor-alto-204.0Hz | given | nahawand (nominal) | 20/20 | 100% | 100% | 0.4 | none |
| lament | lament-minor-alto-204.0Hz | given | hijaz (nominal) | 20/20 | 100% | 100% | 0.3 | none |
| lament | lament-minor-alto-204.0Hz | given | rast (nominal) | 20/20 | 100% | 100% | 0.3 | none |
| lament | lament-minor-alto-204.0Hz | given | bayati (nominal) | 20/20 | 100% | 100% | 0.3 | none |
| lament | lament-minor-alto-204.0Hz | given | saba (nominal) | 20/20 | 100% | 100% | 0.3 | none |
| call | call-major-soprano-270.0Hz | given | nahawand (nominal) | 22/22 | 100% | 100% | 0.7 | none |
| call | call-major-soprano-270.0Hz | given | hijaz (nominal) | 22/22 | 100% | 100% | 0.5 | none |
| call | call-major-soprano-270.0Hz | given | rast (nominal) | 22/22 | 100% | 100% | 0.6 | none |
| call | call-major-soprano-270.0Hz | given | bayati (nominal) | 22/22 | 100% | 100% | 0.6 | none |
| call | call-major-soprano-270.0Hz | given | saba (nominal) | 22/22 | 100% | 100% | 0.6 | none |
| sway | sway-minor-bass-98.0Hz | given | nahawand (nominal) | 19/19 | 100% | 100% | 0.3 | none |
| sway | sway-minor-bass-98.0Hz | given | hijaz (nominal) | 19/19 | 100% | 100% | 0.4 | none |
| sway | sway-minor-bass-98.0Hz | given | rast (nominal) | 19/19 | 100% | 100% | 0.3 | none |
| sway | sway-minor-bass-98.0Hz | given | bayati (nominal) | 19/19 | 100% | 100% | 0.4 | none |
| sway | sway-minor-bass-98.0Hz | given | saba (nominal) | 19/19 | 100% | 100% | 0.4 | none |

## 3. A second take of each vocal

Another random seed: other intonation errors, drift and breath noise.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| arch | arch-major-tenor-146.8Hz | -1 c, major | nahawand (nominal) | 23/23 | 100% | 100% | 0.8 | none |
| arch | arch-major-tenor-146.8Hz | -1 c, major | hijaz (nominal) | 23/23 | 100% | 100% | 0.8 | none |
| arch | arch-major-tenor-146.8Hz | -1 c, major | rast (nominal) | 23/23 | 100% | 100% | 0.8 | none |
| arch | arch-major-tenor-146.8Hz | -1 c, major | bayati (nominal) | 23/23 | 100% | 100% | 0.7 | none |
| arch | arch-major-tenor-146.8Hz | -1 c, major | saba (nominal) | 23/23 | 100% | 100% | 0.8 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | nahawand (nominal) | 20/20 | 100% | 100% | 2.2 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | hijaz (nominal) | 20/20 | 100% | 100% | 2.1 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | rast (nominal) | 20/20 | 100% | 100% | 2.2 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | bayati (nominal) | 20/20 | 100% | 100% | 2.2 | none |
| lament | lament-minor-alto-204.0Hz | +2 c, minor | saba (nominal) | 20/20 | 100% | 100% | 2.1 | none |
| call | call-major-soprano-270.0Hz | +1 c, major | nahawand (nominal) | 22/22 | 100% | 100% | 1.6 | none |
| call | call-major-soprano-270.0Hz | +1 c, major | hijaz (nominal) | 22/22 | 100% | 100% | 1.7 | none |
| call | call-major-soprano-270.0Hz | +1 c, major | rast (nominal) | 22/22 | 100% | 100% | 1.7 | none |
| call | call-major-soprano-270.0Hz | +1 c, major | bayati (nominal) | 22/22 | 100% | 100% | 1.6 | none |
| call | call-major-soprano-270.0Hz | +1 c, major | saba (nominal) | 22/22 | 100% | 100% | 1.6 | none |
| sway | sway-minor-bass-98.0Hz | -3 c, minor | nahawand (nominal) | 19/19 | 100% | 100% | 2.7 | none |
| sway | sway-minor-bass-98.0Hz | -3 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 2.7 | none |
| sway | sway-minor-bass-98.0Hz | -3 c, minor | rast (nominal) | 19/19 | 100% | 100% | 2.8 | none |
| sway | sway-minor-bass-98.0Hz | -3 c, minor | bayati (nominal) | 19/19 | 100% | 100% | 2.7 | none |
| sway | sway-minor-bass-98.0Hz | -3 c, minor | saba (nominal) | 19/19 | 100% | 100% | 2.7 | none |

## 4. Regional flavours

Each result is scored against its own flavour's table.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| arch | arch-major-tenor-146.8Hz | +1 c, major | nahawand (egyptian) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | hijaz (egyptian) | 23/23 | 100% | 100% | 1.2 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | rast (egyptian) | 23/23 | 100% | 100% | 1.4 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | bayati (egyptian) | 23/23 | 100% | 100% | 1.2 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | saba (egyptian) | 23/23 | 100% | 100% | 1.2 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | rast (syrian) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | bayati (syrian) | 23/23 | 100% | 100% | 1.3 | none |
| arch | arch-major-tenor-146.8Hz | +1 c, major | hijaz (early-20c) | 23/23 | 100% | 100% | 1.2 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | nahawand (egyptian) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | hijaz (egyptian) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | rast (egyptian) | 20/20 | 100% | 100% | 3.2 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | bayati (egyptian) | 20/20 | 100% | 100% | 3.4 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | saba (egyptian) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | rast (syrian) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | bayati (syrian) | 20/20 | 100% | 100% | 3.3 | none |
| lament | lament-minor-alto-204.0Hz | +3 c, minor | hijaz (early-20c) | 20/20 | 100% | 100% | 3.3 | none |

## 5. Hard cases

Named cases outside the acceptance set. Low scores here are the engine's limits, not test failures.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| melisma at 100 bpm | melisma-minor-alto-220.0Hz | +3 c, minor | rast (nominal) | 26/26 | 100% | 100% | 3.4 | none |
| melisma at 100 bpm | melisma-minor-alto-220.0Hz | +3 c, minor | hijaz (nominal) | 26/26 | 100% | 100% | 3.5 | none |
| melisma at 100 bpm | melisma-minor-alto-220.0Hz | +3 c, minor | saba (nominal) | 26/26 | 100% | 100% | 3.5 | none |
| melisma at 140 bpm | melisma-minor-alto-220.0Hz | +4 c, minor | rast (nominal) | 25/26 | 100% | 100% | 3.8 | none |
| melisma at 140 bpm | melisma-minor-alto-220.0Hz | +4 c, minor | hijaz (nominal) | 25/26 | 100% | 100% | 3.8 | none |
| melisma at 140 bpm | melisma-minor-alto-220.0Hz | +4 c, minor | saba (nominal) | 25/26 | 100% | 100% | 3.8 | none |
| melisma at 180 bpm | melisma-minor-alto-220.0Hz | +2 c, minor | rast (nominal) | 6/26 | 100% | 91% | 1.6 | none |
| melisma at 180 bpm | melisma-minor-alto-220.0Hz | +2 c, minor | hijaz (nominal) | 6/26 | 100% | 91% | 1.5 | none |
| melisma at 180 bpm | melisma-minor-alto-220.0Hz | +2 c, minor | saba (nominal) | 6/26 | 100% | 91% | 1.6 | none |
| wide vibrato (80 cents at 5 Hz) | lament-minor-tenor-155.0Hz | -2 c, minor | rast (nominal) | 20/20 | 100% | 100% | 1.8 | none |
| wide vibrato (80 cents at 5 Hz) | lament-minor-tenor-155.0Hz | -2 c, minor | hijaz (nominal) | 20/20 | 90% | 100% | 1.8 | note 0 (1.00 s) -21, note 19 (1.50 s) -16 |
| wide vibrato (80 cents at 5 Hz) | lament-minor-tenor-155.0Hz | -2 c, minor | saba (nominal) | 20/20 | 100% | 100% | 1.9 | none |
| slow wide vibrato (60 cents at 4 Hz) | arch-major-alto-196.0Hz | -1 c, major | rast (nominal) | 23/23 | 96% | 100% | 1.4 | note 3 (1.00 s) -19 |
| slow wide vibrato (60 cents at 4 Hz) | arch-major-alto-196.0Hz | -1 c, major | hijaz (nominal) | 23/23 | 91% | 100% | 1.3 | note 22 (1.50 s) -24, note 15 (1.00 s) -16 |
| slow wide vibrato (60 cents at 4 Hz) | arch-major-alto-196.0Hz | -1 c, major | saba (nominal) | 23/23 | 96% | 100% | 1.2 | note 22 (1.50 s) -18 |
| out-of-tune singer (25-cent errors) | arch-major-tenor-146.8Hz | -12 c, major | rast (nominal) | 23/23 | 87% | 100% | 11.5 | note 14 (0.50 s) +138, note 21 (0.25 s) +26, note 11 (1.00 s) -17 |
| out-of-tune singer (25-cent errors) | arch-major-tenor-146.8Hz | -12 c, major | hijaz (nominal) | 23/23 | 87% | 100% | 11.5 | note 14 (0.50 s) +187, note 21 (0.25 s) +38, note 11 (1.00 s) -17 |
| out-of-tune singer (25-cent errors) | arch-major-tenor-146.8Hz | -12 c, major | saba (nominal) | 23/23 | 87% | 100% | 11.4 | note 14 (0.50 s) +187, note 21 (0.25 s) +39, note 11 (1.00 s) -17 |
| badly out-of-tune singer (40-cent errors) | lament-minor-alto-204.0Hz | -8 c, minor | rast (nominal) | 20/20 | 90% | 100% | 8.2 | note 9 (0.25 s) +191, note 16 (0.50 s) +141 |
| badly out-of-tune singer (40-cent errors) | lament-minor-alto-204.0Hz | -8 c, minor | hijaz (nominal) | 20/20 | 90% | 100% | 8.2 | note 16 (0.50 s) +292, note 9 (0.25 s) +91 |
| badly out-of-tune singer (40-cent errors) | lament-minor-alto-204.0Hz | -8 c, minor | saba (nominal) | 20/20 | 90% | 100% | 8.2 | note 16 (0.50 s) +141, note 9 (0.25 s) +91 |
| slow glides (180 ms) | sway-minor-tenor-130.8Hz | -4 c, minor | rast (nominal) | 19/19 | 100% | 100% | 4.1 | none |
| slow glides (180 ms) | sway-minor-tenor-130.8Hz | -4 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 4.1 | none |
| slow glides (180 ms) | sway-minor-tenor-130.8Hz | -4 c, minor | saba (nominal) | 19/19 | 100% | 100% | 4.1 | none |
| melody that ends on the fifth, tonic detected | open-major-tenor-155.0Hz | -504 c, major | rast (nominal) | 10/10 | 70% | 100% | 4.7 | note 0 (0.50 s) +46, note 8 (0.50 s) +46, note 7 (0.50 s) +46 |
| melody that ends on the fifth, tonic detected | open-major-tenor-155.0Hz | -504 c, major | hijaz (nominal) | 10/10 | 70% | 100% | 4.7 | note 8 (0.50 s) -104, note 0 (0.50 s) -104, note 4 (0.50 s) +96 |
| melody that ends on the fifth, tonic detected | open-major-tenor-155.0Hz | -504 c, major | saba (nominal) | 10/10 | 70% | 100% | 4.6 | note 7 (0.50 s) +96, note 2 (0.50 s) +46, note 5 (0.50 s) +46 |
| melody that ends on the fifth, tonic given | open-major-tenor-155.0Hz | given | rast (nominal) | 10/10 | 100% | 100% | 0.3 | none |
| melody that ends on the fifth, tonic given | open-major-tenor-155.0Hz | given | hijaz (nominal) | 10/10 | 100% | 100% | 0.3 | none |
| melody that ends on the fifth, tonic given | open-major-tenor-155.0Hz | given | saba (nominal) | 10/10 | 100% | 100% | 0.3 | none |
| white noise added at 30 dB SNR | call-major-soprano-270.0Hz | -3 c, major | rast (nominal) | 22/22 | 100% | 100% | 3.6 | none |
| white noise added at 30 dB SNR | call-major-soprano-270.0Hz | -3 c, major | hijaz (nominal) | 22/22 | 100% | 100% | 3.5 | none |
| white noise added at 30 dB SNR | call-major-soprano-270.0Hz | -3 c, major | saba (nominal) | 22/22 | 100% | 100% | 3.6 | none |
| white noise added at 20 dB SNR | call-major-soprano-270.0Hz | -3 c, major | rast (nominal) | 22/22 | 100% | 100% | 3.4 | none |
| white noise added at 20 dB SNR | call-major-soprano-270.0Hz | -3 c, major | hijaz (nominal) | 22/22 | 100% | 100% | 3.4 | none |
| white noise added at 20 dB SNR | call-major-soprano-270.0Hz | -3 c, major | saba (nominal) | 22/22 | 100% | 100% | 3.4 | none |
| white noise added at 10 dB SNR | call-major-soprano-270.0Hz | -3 c, major | rast (nominal) | 20/22 | 95% | 100% | 3.0 | note 7 (0.50 s) -17 |
| white noise added at 10 dB SNR | call-major-soprano-270.0Hz | -3 c, major | hijaz (nominal) | 20/22 | 95% | 100% | 2.6 | note 7 (0.50 s) -15 |
| white noise added at 10 dB SNR | call-major-soprano-270.0Hz | -3 c, major | saba (nominal) | 20/22 | 100% | 100% | 2.8 | none |
| tonic given 50 cents too high | sway-minor-bass-98.0Hz | given | rast (nominal) | 19/19 | 0% | 100% | 50.3 | note 16 (0.50 s) -150, note 8 (0.50 s) -100, note 4 (0.50 s) -100, note 11 (1.00 s) -100 |
| tonic given 50 cents too high | sway-minor-bass-98.0Hz | given | hijaz (nominal) | 19/19 | 0% | 100% | 50.3 | note 4 (0.50 s) -250, note 11 (1.00 s) -250, note 13 (0.25 s) -248, note 8 (0.50 s) -150 |
| tonic given 50 cents too high | sway-minor-bass-98.0Hz | given | saba (nominal) | 19/19 | 0% | 100% | 50.4 | note 8 (0.50 s) -150, note 17 (0.50 s) -149, note 4 (0.50 s) -100, note 11 (1.00 s) -100 |
| tonic given 100 cents too high | sway-minor-bass-98.0Hz | given | rast (nominal) | 19/19 | 0% | 100% | 50.2 | note 7 (0.50 s) -101, note 2 (0.50 s) +100, note 12 (0.50 s) +100, note 6 (0.50 s) -100 |
| tonic given 100 cents too high | sway-minor-bass-98.0Hz | given | hijaz (nominal) | 19/19 | 21% | 100% | 99.8 | note 1 (0.50 s) -200, note 4 (0.50 s) -200, note 11 (1.00 s) -200, note 13 (0.25 s) -198 |
| tonic given 100 cents too high | sway-minor-bass-98.0Hz | given | saba (nominal) | 19/19 | 21% | 100% | 99.6 | note 7 (0.50 s) -201, note 9 (0.50 s) -199, note 5 (1.00 s) -199, note 8 (0.50 s) -100 |
| tonic given 200 cents too high | sway-minor-bass-98.0Hz | given | rast (nominal) | 19/19 | 37% | 100% | 49.9 | note 16 (0.50 s) -200, note 13 (0.25 s) +52, note 17 (0.50 s) +51, note 0 (0.50 s) +50 |
| tonic given 200 cents too high | sway-minor-bass-98.0Hz | given | hijaz (nominal) | 19/19 | 42% | 100% | 99.6 | note 2 (0.50 s) +100, note 3 (0.50 s) +100, note 12 (0.50 s) +100, note 10 (0.50 s) +100 |
| tonic given 200 cents too high | sway-minor-bass-98.0Hz | given | saba (nominal) | 19/19 | 26% | 100% | 50.4 | note 16 (0.50 s) -200, note 7 (0.50 s) -101, note 3 (0.50 s) +100, note 10 (0.50 s) +100 |
| sample rate 8000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | rast (nominal) | 19/19 | 95% | 95% | 4.5 | note 10 (0.50 s) -21 |
| sample rate 8000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | hijaz (nominal) | 19/19 | 95% | 95% | 4.2 | note 10 (0.50 s) -19 |
| sample rate 8000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | saba (nominal) | 19/19 | 100% | 100% | 4.4 | none |
| sample rate 16000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | rast (nominal) | 19/19 | 100% | 100% | 3.7 | none |
| sample rate 16000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 3.7 | none |
| sample rate 16000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | saba (nominal) | 19/19 | 100% | 100% | 3.7 | none |
| sample rate 22050 Hz | sway-minor-alto-196.0Hz | +3 c, minor | rast (nominal) | 19/19 | 100% | 100% | 3.2 | none |
| sample rate 22050 Hz | sway-minor-alto-196.0Hz | +3 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 3.3 | none |
| sample rate 22050 Hz | sway-minor-alto-196.0Hz | +3 c, minor | saba (nominal) | 19/19 | 100% | 100% | 3.3 | none |
| sample rate 48000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | rast (nominal) | 19/19 | 100% | 100% | 3.7 | none |
| sample rate 48000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | hijaz (nominal) | 19/19 | 100% | 100% | 3.7 | none |
| sample rate 48000 Hz | sway-minor-alto-196.0Hz | +4 c, minor | saba (nominal) | 19/19 | 100% | 100% | 3.8 | none |

Melisma by note length (short: under 0.15 s; medium: 0.15 to 0.30 s; long: 0.30 s or more):

| case | target | short notes | medium notes | long notes |
|---|---|---|---|---|
| melisma at 100 bpm | rast | – of 0 | 100% of 20 | 100% of 6 |
| melisma at 100 bpm | hijaz | – of 0 | 100% of 20 | 100% of 6 |
| melisma at 100 bpm | saba | – of 0 | 100% of 20 | 100% of 6 |
| melisma at 140 bpm | rast | 100% of 19 | 100% of 2 | 100% of 4 |
| melisma at 140 bpm | hijaz | 100% of 19 | 100% of 2 | 100% of 4 |
| melisma at 140 bpm | saba | 100% of 19 | 100% of 2 | 100% of 4 |
| melisma at 180 bpm | rast | – of 0 | 100% of 2 | 100% of 4 |
| melisma at 180 bpm | hijaz | – of 0 | 100% of 2 | 100% of 4 |
| melisma at 180 bpm | saba | – of 0 | 100% of 2 | 100% of 4 |

Warnings the engine raised in these cases:

- **wide vibrato (80 cents at 5 Hz)**: The retuned vocal peaked at 1.00 and was scaled down to stay within -1..1.
- **wide vibrato (80 cents at 5 Hz)**: The retuned vocal peaked at 1.01 and was scaled down to stay within -1..1.
- **slow wide vibrato (60 cents at 4 Hz)**: The retuned vocal peaked at 1.12 and was scaled down to stay within -1..1.
- **slow wide vibrato (60 cents at 4 Hz)**: The retuned vocal peaked at 1.14 and was scaled down to stay within -1..1.
- **slow wide vibrato (60 cents at 4 Hz)**: The retuned vocal peaked at 1.13 and was scaled down to stay within -1..1.
- **out-of-tune singer (25-cent errors)**: 1 of 22 notes lay more than 40 cents from any degree of the major scale on this tonic and were sent to the nearest one. The tonic may be out of tune with the singer.
- **out-of-tune singer (25-cent errors)**: The retuned vocal peaked at 1.05 and was scaled down to stay within -1..1.
- **badly out-of-tune singer (40-cent errors)**: The tonic is uncertain: the melody fits no scale closely, as when it does not come to rest on its tonic. The next candidate is 152.5 Hz in bayati.
- **badly out-of-tune singer (40-cent errors)**: 5 of 20 notes lay more than 40 cents from any degree of the minor scale on this tonic and were sent to the nearest one. The tonic may be out of tune with the singer.
- **slow glides (180 ms)**: The retuned vocal peaked at 1.03 and was scaled down to stay within -1..1.
- **slow glides (180 ms)**: The retuned vocal peaked at 1.00 and was scaled down to stay within -1..1.
- **melody that ends on the fifth, tonic detected**: The tonic is uncertain: the melody fits no scale closely, as when it does not come to rest on its tonic. The next candidate is 154.7 Hz in major.
- **white noise added at 30 dB SNR**: The retuned vocal peaked at 1.11 and was scaled down to stay within -1..1.
- **white noise added at 30 dB SNR**: 2 notes could not be measured in the retuned vocal (no clear pitch there) and are left out of the score.
- **white noise added at 20 dB SNR**: The retuned vocal peaked at 1.12 and was scaled down to stay within -1..1.
- **white noise added at 20 dB SNR**: 1 notes could not be measured in the retuned vocal (no clear pitch there) and are left out of the score.
- **white noise added at 20 dB SNR**: The retuned vocal peaked at 1.13 and was scaled down to stay within -1..1.
- **white noise added at 10 dB SNR**: The retuned vocal peaked at 1.17 and was scaled down to stay within -1..1.
- **white noise added at 10 dB SNR**: 1 notes could not be measured in the retuned vocal (no clear pitch there) and are left out of the score.
- **white noise added at 10 dB SNR**: The retuned vocal peaked at 1.15 and was scaled down to stay within -1..1.
- **white noise added at 10 dB SNR**: The retuned vocal peaked at 1.16 and was scaled down to stay within -1..1.
- **tonic given 50 cents too high**: 18 of 19 notes lay more than 40 cents from any degree of the nahawand scale on this tonic and were sent to the nearest one. The tonic may be out of tune with the singer.
- **tonic given 100 cents too high**: The retuned vocal peaked at 1.00 and was scaled down to stay within -1..1.
- **tonic given 200 cents too high**: 4 of 19 notes lay more than 40 cents from any degree of the hijaz scale on this tonic and were sent to the nearest one. The tonic may be out of tune with the singer.

## 6. A vocal already in a maqam

Melodies sung on one maqam's nominal degrees and recoloured to the other four.

| case | vocal | tonic (error, mode) | target | notes measured | within 15 c (measured from outside) | within 15 c (engine's own report) | median error (c) | notes off by more than 15 c |
|---|---|---|---|---|---|---|---|---|
| rast source, tonic detected | arch-rast-tenor-146.8Hz | -1 c, rast | nahawand (nominal) | 23/23 | 100% | 100% | 1.1 | none |
| rast source, tonic detected | arch-rast-tenor-146.8Hz | -1 c, rast | hijaz (nominal) | 23/23 | 100% | 100% | 1.2 | none |
| rast source, tonic detected | arch-rast-tenor-146.8Hz | -1 c, rast | bayati (nominal) | 23/23 | 100% | 100% | 1.2 | none |
| rast source, tonic detected | arch-rast-tenor-146.8Hz | -1 c, rast | saba (nominal) | 23/23 | 100% | 100% | 1.2 | none |
| rast source, tonic and mode given | arch-rast-tenor-146.8Hz | given | nahawand (nominal) | 23/23 | 100% | 100% | 0.6 | none |
| rast source, tonic and mode given | arch-rast-tenor-146.8Hz | given | hijaz (nominal) | 23/23 | 100% | 100% | 0.5 | none |
| rast source, tonic and mode given | arch-rast-tenor-146.8Hz | given | bayati (nominal) | 23/23 | 100% | 100% | 0.5 | none |
| rast source, tonic and mode given | arch-rast-tenor-146.8Hz | given | saba (nominal) | 23/23 | 100% | 100% | 0.5 | none |
| bayati source, tonic detected | lament-bayati-alto-204.0Hz | +1 c, bayati | nahawand (nominal) | 20/20 | 100% | 100% | 0.7 | none |
| bayati source, tonic detected | lament-bayati-alto-204.0Hz | +1 c, bayati | hijaz (nominal) | 20/20 | 100% | 100% | 0.7 | none |
| bayati source, tonic detected | lament-bayati-alto-204.0Hz | +1 c, bayati | rast (nominal) | 20/20 | 100% | 100% | 0.7 | none |
| bayati source, tonic detected | lament-bayati-alto-204.0Hz | +1 c, bayati | saba (nominal) | 20/20 | 100% | 100% | 0.7 | none |
| bayati source, tonic and mode given | lament-bayati-alto-204.0Hz | given | nahawand (nominal) | 20/20 | 100% | 100% | 0.2 | none |
| bayati source, tonic and mode given | lament-bayati-alto-204.0Hz | given | hijaz (nominal) | 20/20 | 100% | 100% | 0.2 | none |
| bayati source, tonic and mode given | lament-bayati-alto-204.0Hz | given | rast (nominal) | 20/20 | 100% | 100% | 0.2 | none |
| bayati source, tonic and mode given | lament-bayati-alto-204.0Hz | given | saba (nominal) | 20/20 | 100% | 100% | 0.2 | none |
| saba source, tonic detected | sway-saba-bass-98.0Hz | -1 c, saba | nahawand (nominal) | 19/19 | 100% | 100% | 0.8 | none |
| saba source, tonic detected | sway-saba-bass-98.0Hz | -1 c, saba | hijaz (nominal) | 19/19 | 100% | 100% | 0.8 | none |
| saba source, tonic detected | sway-saba-bass-98.0Hz | -1 c, saba | rast (nominal) | 19/19 | 100% | 100% | 0.7 | none |
| saba source, tonic detected | sway-saba-bass-98.0Hz | -1 c, saba | bayati (nominal) | 19/19 | 100% | 100% | 0.7 | none |
| saba source, tonic and mode given | sway-saba-bass-98.0Hz | given | nahawand (nominal) | 19/19 | 100% | 100% | 0.4 | none |
| saba source, tonic and mode given | sway-saba-bass-98.0Hz | given | hijaz (nominal) | 19/19 | 100% | 100% | 0.4 | none |
| saba source, tonic and mode given | sway-saba-bass-98.0Hz | given | rast (nominal) | 19/19 | 100% | 100% | 0.4 | none |
| saba source, tonic and mode given | sway-saba-bass-98.0Hz | given | bayati (nominal) | 19/19 | 100% | 100% | 0.4 | none |
| hijaz source, tonic detected | call-hijaz-soprano-270.0Hz | -0 c, hijaz | nahawand (nominal) | 22/22 | 100% | 100% | 1.0 | none |
| hijaz source, tonic detected | call-hijaz-soprano-270.0Hz | -0 c, hijaz | rast (nominal) | 22/22 | 100% | 100% | 0.9 | none |
| hijaz source, tonic detected | call-hijaz-soprano-270.0Hz | -0 c, hijaz | bayati (nominal) | 22/22 | 100% | 100% | 1.0 | none |
| hijaz source, tonic detected | call-hijaz-soprano-270.0Hz | -0 c, hijaz | saba (nominal) | 22/22 | 100% | 100% | 1.0 | none |
| hijaz source, tonic and mode given | call-hijaz-soprano-270.0Hz | given | nahawand (nominal) | 22/22 | 100% | 100% | 1.1 | none |
| hijaz source, tonic and mode given | call-hijaz-soprano-270.0Hz | given | rast (nominal) | 22/22 | 100% | 100% | 1.0 | none |
| hijaz source, tonic and mode given | call-hijaz-soprano-270.0Hz | given | bayati (nominal) | 22/22 | 100% | 100% | 0.9 | none |
| hijaz source, tonic and mode given | call-hijaz-soprano-270.0Hz | given | saba (nominal) | 22/22 | 100% | 100% | 0.9 | none |
| nahawand source, tonic detected | lament-nahawand-tenor-155.0Hz | -0 c, nahawand | hijaz (nominal) | 20/20 | 100% | 100% | 0.6 | none |
| nahawand source, tonic detected | lament-nahawand-tenor-155.0Hz | -0 c, nahawand | rast (nominal) | 20/20 | 100% | 100% | 0.6 | none |
| nahawand source, tonic detected | lament-nahawand-tenor-155.0Hz | -0 c, nahawand | bayati (nominal) | 20/20 | 100% | 100% | 0.6 | none |
| nahawand source, tonic detected | lament-nahawand-tenor-155.0Hz | -0 c, nahawand | saba (nominal) | 20/20 | 100% | 100% | 0.6 | none |
| nahawand source, tonic and mode given | lament-nahawand-tenor-155.0Hz | given | hijaz (nominal) | 20/20 | 100% | 100% | 0.4 | none |
| nahawand source, tonic and mode given | lament-nahawand-tenor-155.0Hz | given | rast (nominal) | 20/20 | 100% | 100% | 0.4 | none |
| nahawand source, tonic and mode given | lament-nahawand-tenor-155.0Hz | given | bayati (nominal) | 20/20 | 100% | 100% | 0.4 | none |
| nahawand source, tonic and mode given | lament-nahawand-tenor-155.0Hz | given | saba (nominal) | 20/20 | 100% | 100% | 0.4 | none |

## 7. Tonic detection: major and minor melodies

48 vocals. Tonic on the right note (within 25 cents, any octave): **40/48**. Right octave as well: 40/48. Source scale named correctly: 47/48. Median size of the tonic error where the note is right: 1.6 cents.

| melody | vocals | tonic right | octave right | scale named right | flagged uncertain |
|---|---|---|---|---|---|
| arch | 8 | 8 | 8 | 8 | 0 |
| lament | 8 | 8 | 8 | 8 | 0 |
| call | 8 | 8 | 8 | 8 | 0 |
| sway | 8 | 8 | 8 | 8 | 0 |
| melisma | 8 | 8 | 8 | 8 | 0 |
| open | 8 | 0 | 0 | 7 | 8 |

Vocals whose tonic was put on the wrong note:

| vocal | true tonic (Hz) | detected (Hz) | error (c) | true scale | detected scale | flagged uncertain |
|---|---|---|---|---|---|---|
| open-major-bass-98.0Hz | 98.00 | 146.53 | -503.6 | major | major | yes |
| open-major-bass-110.0Hz | 110.00 | 164.47 | -503.6 | major | major | yes |
| open-major-tenor-130.8Hz | 130.81 | 196.33 | -497.0 | major | rast | yes |
| open-major-tenor-155.0Hz | 155.00 | 232.27 | -499.7 | major | major | yes |
| open-major-alto-196.0Hz | 196.00 | 293.56 | -500.7 | major | major | yes |
| open-major-alto-226.0Hz | 226.00 | 337.50 | -505.7 | major | major | yes |
| open-major-soprano-261.6Hz | 261.63 | 390.80 | -505.3 | major | major | yes |
| open-major-soprano-300.0Hz | 300.00 | 448.79 | -502.7 | major | major | yes |

## 8. Tonic detection: melodies sung in a maqam

20 vocals. Tonic on the right note (within 25 cents, any octave): **20/20**. Right octave as well: 20/20. Source scale named correctly: 20/20. Median size of the tonic error where the note is right: 1.4 cents.

| sung in | vocals | tonic right | octave right | scale named right | flagged uncertain |
|---|---|---|---|---|---|
| nahawand | 4 | 4 | 4 | 4 | 0 |
| hijaz | 4 | 4 | 4 | 4 | 0 |
| rast | 4 | 4 | 4 | 4 | 0 |
| bayati | 4 | 4 | 4 | 4 | 0 |
| saba | 4 | 4 | 4 | 4 | 0 |

## 9. Formants

One held vowel per row. 'Envelope shift' is how far the spectral envelope slid along the frequency axis against the untouched vowel (0 means the formants stayed); 'difference' is the rms difference between the two envelopes in dB after matching their level.

Two known answers are measured beside the engine, the same way. The **control** is the same vowel sung at the new pitch by the synthesiser: its formants did not move, so the right reading is 0. The **resampled** version is a plain speed-change shift: its formants moved with the pitch, so the right reading is the move itself. An envelope can only be read where the harmonics are, and when the pitch is close to the first formant there are too few of them. A row is therefore marked **readable** only if the measure reads the control within 20 cents and at least 50% of the move on the resampled version. On the other rows the measure says nothing reliable about the engine, in either direction.

| voice | vowel | pitch (Hz) | asked (c) | pitch moved (c) | envelope shift, engine (c) | difference, engine (dB) | envelope shift, control (c) | envelope shift, resampled (c) | readable |
|---|---|---|---|---|---|---|---|---|---|
| bass | a | 98 | -150 | -150.7 | +2.7 | 0.54 | +1.2 | -130.8 | yes |
| bass | a | 98 | -50 | -50.8 | -3.4 | 0.45 | -3.3 | -44.2 | yes |
| bass | a | 98 | +50 | +50.7 | +4.7 | 0.44 | +4.5 | +45.8 | yes |
| bass | a | 98 | +150 | +150.1 | -1.2 | 0.73 | +1.2 | +142.1 | yes |
| bass | e | 98 | -150 | -149.4 | +2.9 | 0.61 | -0.7 | -144.8 | yes |
| bass | e | 98 | -50 | -50.4 | +0.9 | 0.48 | -4.3 | -48.8 | yes |
| bass | e | 98 | +50 | +50.6 | +5.7 | 0.55 | +3.4 | +48.5 | yes |
| bass | e | 98 | +150 | +149.9 | +6.2 | 0.75 | +3.1 | +143.5 | yes |
| bass | i | 98 | -150 | -150.0 | +1.5 | 0.57 | -5.3 | -142.0 | yes |
| bass | i | 98 | -50 | -50.2 | +0.8 | 0.43 | -3.3 | -47.6 | yes |
| bass | i | 98 | +50 | +49.8 | +0.1 | 0.53 | +1.8 | +46.4 | yes |
| bass | i | 98 | +150 | +149.7 | +2.2 | 0.60 | +2.5 | +128.9 | yes |
| bass | o | 98 | -150 | -149.3 | +7.3 | 0.66 | -14.6 | -82.9 | yes |
| bass | o | 98 | -50 | -50.8 | -1.6 | 0.49 | -7.9 | -28.2 | yes |
| bass | o | 98 | +50 | +50.8 | +15.8 | 0.63 | +5.2 | +28.2 | yes |
| bass | o | 98 | +150 | +150.1 | +13.3 | 0.82 | +8.0 | +85.3 | yes |
| bass | u | 98 | -150 | -150.3 | +13.6 | 0.54 | -10.4 | -135.7 | yes |
| bass | u | 98 | -50 | -50.4 | +6.3 | 0.42 | -5.2 | -43.9 | yes |
| bass | u | 98 | +50 | +50.0 | +20.6 | 0.58 | +8.2 | +43.1 | yes |
| bass | u | 98 | +150 | +149.4 | +13.9 | 0.62 | +19.7 | +131.9 | yes |
| tenor | a | 155 | -150 | -149.7 | +8.1 | 0.85 | -5.2 | -130.1 | yes |
| tenor | a | 155 | -50 | -49.8 | -2.0 | 0.64 | -8.1 | -43.4 | yes |
| tenor | a | 155 | +50 | +50.0 | +16.6 | 0.70 | +5.4 | +44.6 | yes |
| tenor | a | 155 | +150 | +150.2 | +12.1 | 1.10 | -4.5 | +139.1 | yes |
| tenor | e | 155 | -150 | -149.8 | +3.5 | 0.53 | -0.8 | -142.2 | yes |
| tenor | e | 155 | -50 | -50.0 | +2.3 | 0.47 | -2.2 | -47.8 | yes |
| tenor | e | 155 | +50 | +50.2 | +8.6 | 0.56 | +0.6 | +48.5 | yes |
| tenor | e | 155 | +150 | +149.9 | +6.6 | 0.61 | -1.6 | +144.1 | yes |
| tenor | i | 155 | -150 | -149.5 | +3.8 | 1.54 | -18.1 | -140.3 | yes |
| tenor | i | 155 | -50 | -49.5 | -0.4 | 1.34 | -9.0 | -47.0 | yes |
| tenor | i | 155 | +50 | +50.2 | +6.7 | 1.44 | +7.6 | +44.7 | yes |
| tenor | i | 155 | +150 | +150.2 | +20.3 | 1.89 | +22.2 | +126.8 | no |
| tenor | o | 155 | -150 | -150.0 | +5.6 | 0.54 | +5.4 | -41.0 | no |
| tenor | o | 155 | -50 | -50.1 | +0.2 | 0.38 | -0.3 | -14.1 | no |
| tenor | o | 155 | +50 | +50.0 | +10.8 | 0.49 | -3.6 | +13.9 | no |
| tenor | o | 155 | +150 | +150.1 | +12.4 | 0.64 | -13.3 | +39.4 | no |
| tenor | u | 155 | -150 | -149.8 | +22.7 | 1.41 | -44.4 | -130.1 | no |
| tenor | u | 155 | -50 | -49.8 | +15.5 | 1.16 | -18.1 | -41.8 | yes |
| tenor | u | 155 | +50 | +50.1 | +47.5 | 1.42 | +14.4 | +41.6 | yes |
| tenor | u | 155 | +150 | +150.1 | +92.2 | 2.00 | +25.2 | +128.2 | no |
| alto | a | 233 | -150 | -150.1 | +10.1 | 0.66 | -3.3 | -119.3 | yes |
| alto | a | 233 | -50 | -50.2 | +7.0 | 0.58 | -11.5 | -39.7 | yes |
| alto | a | 233 | +50 | +50.0 | +17.2 | 0.69 | +5.8 | +40.7 | yes |
| alto | a | 233 | +150 | +149.9 | +11.7 | 0.73 | +1.2 | +126.5 | yes |
| alto | e | 233 | -150 | -149.7 | +4.9 | 0.63 | -0.9 | -140.5 | yes |
| alto | e | 233 | -50 | -49.6 | -2.9 | 0.69 | -13.2 | -47.3 | yes |
| alto | e | 233 | +50 | +50.6 | +14.3 | 0.79 | +6.9 | +48.0 | yes |
| alto | e | 233 | +150 | +150.7 | -2.6 | 0.81 | -10.0 | +142.2 | yes |
| alto | i | 233 | -150 | -149.9 | +2.9 | 0.87 | -7.3 | -150.4 | yes |
| alto | i | 233 | -50 | -49.7 | -1.2 | 0.77 | -10.7 | -50.0 | yes |
| alto | i | 233 | +50 | +50.3 | +11.0 | 0.84 | +4.1 | +49.1 | yes |
| alto | i | 233 | +150 | +150.0 | +7.2 | 1.06 | +0.5 | +147.6 | yes |
| alto | o | 233 | -150 | -150.1 | +7.7 | 1.00 | +2.6 | -140.7 | yes |
| alto | o | 233 | -50 | -50.2 | +2.8 | 0.75 | -3.7 | -46.6 | yes |
| alto | o | 233 | +50 | +49.9 | +20.2 | 0.94 | +15.8 | +47.9 | yes |
| alto | o | 233 | +150 | +149.8 | +28.9 | 1.29 | +31.3 | +131.7 | no |
| alto | u | 233 | -150 | -150.3 | -0.9 | 1.33 | -6.7 | -103.8 | yes |
| alto | u | 233 | -50 | -50.0 | -7.7 | 0.68 | -13.2 | -33.4 | yes |
| alto | u | 233 | +50 | +49.8 | +33.2 | 1.02 | +21.2 | +32.8 | no |
| alto | u | 233 | +150 | +149.9 | +72.2 | 1.79 | +68.0 | +95.7 | no |
| soprano | a | 349 | -150 | -150.2 | +17.3 | 1.01 | -6.0 | -108.8 | yes |
| soprano | a | 349 | -50 | -50.2 | +6.4 | 0.78 | +3.4 | -36.4 | yes |
| soprano | a | 349 | +50 | +49.8 | +23.4 | 0.88 | +3.6 | +37.6 | yes |
| soprano | a | 349 | +150 | +150.0 | +28.7 | 1.18 | -2.1 | +117.5 | yes |
| soprano | e | 349 | -150 | -149.9 | +10.9 | 1.50 | -13.2 | -130.7 | yes |
| soprano | e | 349 | -50 | -49.9 | +1.4 | 1.20 | -1.3 | -44.5 | yes |
| soprano | e | 349 | +50 | +50.0 | +31.4 | 1.28 | +10.5 | +44.9 | yes |
| soprano | e | 349 | +150 | +149.7 | +42.5 | 1.85 | +37.2 | +130.7 | no |
| soprano | i | 349 | -150 | -150.1 | +25.6 | 1.84 | -28.4 | -143.6 | no |
| soprano | i | 349 | -50 | -50.1 | +7.4 | 1.71 | -19.0 | -48.3 | yes |
| soprano | i | 349 | +50 | +49.8 | +29.6 | 1.69 | -2.8 | +45.6 | yes |
| soprano | i | 349 | +150 | +149.8 | +8.2 | 1.89 | +13.6 | +124.9 | yes |
| soprano | o | 349 | -150 | -150.0 | +11.5 | 1.44 | -50.0 | -50.8 | no |
| soprano | o | 349 | -50 | -50.1 | +7.3 | 1.19 | -16.9 | -16.1 | no |
| soprano | o | 349 | +50 | +49.7 | +20.8 | 1.25 | +9.1 | +15.6 | no |
| soprano | o | 349 | +150 | +150.0 | +40.6 | 1.72 | +4.1 | +45.8 | no |
| soprano | u | 349 | -150 | -150.3 | -21.0 | 1.35 | -56.4 | -84.1 | no |
| soprano | u | 349 | -50 | -50.4 | -10.1 | 0.66 | -27.0 | -28.1 | no |
| soprano | u | 349 | +50 | +49.7 | +37.4 | 0.90 | +27.1 | +27.9 | no |
| soprano | u | 349 | +150 | +149.9 | +89.2 | 1.79 | +42.5 | +81.6 | no |

- moves of 50 cents: 33 of 40 rows readable. In those, the envelope shift with the engine was median 6.7 c, largest 47.5 c (control: median 5.4 c; resampled: median 44.9 c), and the difference median 0.69 dB, largest 1.71 dB. Not readable: tenor 'o' (2), alto 'u' (1), soprano 'o' (2), soprano 'u' (2); there the control itself read up to 27.1 c and the engine up to 37.4 c. Over all 40 rows regardless: engine median 7.3 c, largest 47.5 c.
- moves of 150 cents: 27 of 40 rows readable. In those, the envelope shift with the engine was median 7.2 c, largest 28.7 c (control: median 4.5 c; resampled: median 135.7 c), and the difference median 0.75 dB, largest 1.89 dB. Not readable: tenor 'i' (1), tenor 'o' (2), tenor 'u' (2), alto 'o' (1), alto 'u' (1), soprano 'e' (1), soprano 'i' (1), soprano 'o' (2), soprano 'u' (2); there the control itself read up to 68.0 c and the engine up to 92.2 c. Over all 40 rows regardless: engine median 10.5 c, largest 92.2 c.
- resynthesis with no pitch change at all (20 cases), which is the vocoder's own colour: difference median 0.60 dB, largest 1.64 dB; envelope shift median 6.2 c, largest 27.2 c

## 10. The pitch trackers

Against the pitch the test voice really had, frame by frame.

| vocal | tracker | median error (c) | 95th percentile (c) | frames within 5 c | frames off by more than 50 c | voiced frames found |
|---|---|---|---|---|---|---|
| arch-major-tenor-146.8Hz | Harvest + StoneMask (WORLD) | 1.09 | 5.9 | 93% | 0.07% | 100% |
| arch-major-tenor-146.8Hz | YIN (NumPy) | 1.67 | 8.3 | 88% | 0.28% | 100% |
| lament-minor-alto-204.0Hz | Harvest + StoneMask (WORLD) | 0.89 | 4.2 | 96% | 0.08% | 100% |
| lament-minor-alto-204.0Hz | YIN (NumPy) | 1.54 | 7.0 | 91% | 0.16% | 100% |
| call-major-soprano-270.0Hz | Harvest + StoneMask (WORLD) | 0.97 | 9.0 | 90% | 0.12% | 100% |
| call-major-soprano-270.0Hz | YIN (NumPy) | 2.00 | 9.9 | 83% | 0.65% | 100% |
| sway-minor-bass-98.0Hz | Harvest + StoneMask (WORLD) | 0.97 | 5.4 | 95% | 0.09% | 100% |
| sway-minor-bass-98.0Hz | YIN (NumPy) | 1.30 | 7.8 | 92% | 0.19% | 100% |

## 11. Time taken

One process, one thread, on the machine named above.

| vocal | length (s) | extract_pitch (s) | analyse (s) | apply, one maqam (s) | retune with a pitch track passed in (s) | memory an Analysis holds (MB) |
|---|---|---|---|---|---|---|
| arch-major-tenor-146.8Hz | 15.9 | 1.29 | 2.44 | 0.32 | 1.52 | 55 |
| lament-minor-alto-204.0Hz | 13.9 | 1.14 | 2.10 | 0.32 | 1.30 | 48 |
| call-major-soprano-270.0Hz | 13.9 | 1.09 | 2.01 | 0.38 | 1.32 | 48 |
| sway-minor-bass-98.0Hz | 12.4 | 1.08 | 2.14 | 0.19 | 1.24 | 43 |

## 12. Length

Output length equal to input length, sample for sample: 176 of 176 retuned vocals.

