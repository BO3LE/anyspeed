# Listening check of the maqam engine

The maqam engine has only been measured, never heard ([MAQAM_ENGINE.md](MAQAM_ENGINE.md),
section 6). This page is the form for the people who listen. It asks simple questions on purpose:
the answers decide whether the output may be called "in a maqam" anywhere, and until they are in,
it may not. **Nothing here claims an authentic maqam performance.** The engine moves the sung notes
onto a maqam's interval sizes; the melody, its phrases and its resting notes stay the original
song's.

## The samples

Made on this machine by `packages/maqam/scripts/listening_samples.py`, with the Studio's own
pipeline and the **local voice only** (signal processing; no ElevenLabs, no network, no credits).
They are in `packages/maqam/out/listening/` (git-ignored, about 21 MB) and can be remade with:

```bash
services/studio/.venv/Scripts/python packages/maqam/scripts/listening_samples.py     # Windows
services/studio/.venv/bin/python packages/maqam/scripts/listening_samples.py         # macOS, Linux
```

| Folder | Song (licence allows changes) | Excerpt | Files |
|---|---|---|---|
| `017602/` | "Resuscitation Distillery Blues", Wooden Wand | 14–29 s | `original.wav`, `rast.wav`, `bayati.wav`, `hijaz.wav` |
| `010567/` | "Art set free", Nicky Cook | 8–23 s | the same four |
| `003957/` | "unititlednew", Miss Derringer | 0–15 s | the same four |

`samples.json` beside them holds what the engine reported for each file. Know before listening:

- **The songs were not separated into voice and backing.** Demucs is not installed here, so the
  Studio treated the whole mix as the vocal: the backing is retuned and re-voiced together with the
  singer, and Rast and Bayati add a drone. That is what the Studio does today without separation; it is
  not what it would do with it.
- The three songs were chosen because the engine's tonic was the same in two windows of the preview
  and matched a key read from the mix by another method. They are the most promising of the 122
  songs measured, not typical ones. The engine still called the tonic of all three uncertain.
- Checks that need no ears, from `samples.json`: no file clips (peaks 0.64 to 0.89; where the
  retuned audio went above 1.0 it was scaled down, and the warning says so); 76% to 85% of the notes
  were measured within 15 cents of the degree they were sent to (100% on the clean synthetic vocals of
  MAQAM_ENGINE.md, section 4); of the moves of 50 cents or more between neighbouring notes, 22 of 22,
  17 of 18 and 20 to 21 of 25 kept their direction. A reversed move is two notes close together sent
  to degrees in the other order, which a listener may hear as a changed melody.

## How to listen

1. Play `original.wav` first, then each maqam file. Headphones, a quiet room, the same volume.
2. Hum or play the home note (tonic) you hear in the original. Compare it with the one in
   `samples.json` (`tonic_hz`; 92 Hz is about F♯2, 101.8 Hz about G♯2/A♭2, 123.7 Hz about B2; any
   octave counts).
3. Fill in one row per file. Leave a cell empty rather than guess. Several listeners may each add rows.

Scales: **1** = no / very bad, **3** = partly, **5** = yes / very good.

| Date | Listener (initials; knows the maqamat? y/n) | File | Tonic correct? (y / n / can't tell; if n, which note?) | Maqam recognisable? (1–5) | Artefacts: buzz, metallic, warble, clicks (1 = none … 5 = severe) | Balance: voice against backing and drone (1–5) | Melody still the song's? (1–5) | Notes |
|---|---|---|---|---|---|---|---|---|
| | | 017602/rast | | | | | | |
| | | 017602/bayati | | | | | | |
| | | 017602/hijaz | | | | | | |
| | | 010567/rast | | | | | | |
| | | 010567/bayati | | | | | | |
| | | 010567/hijaz | | | | | | |
| | | 003957/rast | | | | | | |
| | | 003957/bayati | | | | | | |
| | | 003957/hijaz | | | | | | |

**Questions for a listener who knows the maqamat** (one line each is enough):

1. Which of the three maqamat, if any, would you recognise without being told its name?
2. Rast's third and Bayati's second are quarter tones (350 and 150 cents above the tonic here). Do
   they sound like the intervals you know, too wide, or too narrow?
3. When the tonic the engine chose was wrong, did that alone make the maqam unrecognisable?
4. Anything that sounds broken rather than merely unfamiliar?

## Results

| Date | Listeners | Summary |
|---|---|---|
| not done yet | | |
