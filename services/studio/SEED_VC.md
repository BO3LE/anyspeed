# Seed-VC on Apple Silicon: what was found, and the decision it leaves

Seed-VC is the free, local singing-voice converter the roadmap names as the best candidate for a
second provider next to ElevenLabs (roadmap, section 4). This note answers one question: could it
run on the presentation laptop, and what would a trial take?

**Nothing was installed and nothing was downloaded.** No code of Seed-VC was run, no weights
were fetched, and no Seed-VC file is in this repository. Everything below comes from the
project's public pages, read on 20 December 2026 through a page reader, plus three facts about
this machine that were looked up locally. Wording quoted from those pages should be re-checked
before anyone relies on it.

Prefixes used for the sources: `R` = `https://raw.githubusercontent.com/Plachtaa/seed-vc/main`,
`G` = `https://github.com/Plachtaa/seed-vc`, `HF` = `https://huggingface.co`.

## 1. In short

| Question | Answer | Source |
|---|---|---|
| Is the project alive? | No. The repository was archived on 21 November 2025 and is read-only. Its last changelog entry is from 3 March 2025. | `G/pull/138`, `R/README.md` |
| Licence | GPL-3.0, for the code and for the published checkpoints. | `R/LICENSE`, `HF/Plachta/Seed-VC` (tag `gpl-3.0`) |
| Does it support Apple Silicon? | Yes, since 3 March 2025: its own requirements file for "Mac M Series", and it uses the Apple GPU (MPS). | `R/README.md`, `G/pull/138` |
| Is there a singing model? | Yes: `seed-uvit-whisper-base`, 44,100 Hz, 200 million parameters, described as "strong zero-shot performance, singing voice conversion". | `R/README.md` |
| Does it need training per voice? | No. It takes a reference recording of 1 to 30 seconds of the target voice. | `R/README.md` |
| How much would be downloaded? | About 2.49 GB of weights for the singing path, plus a Python environment whose size is not known. | section 3 |
| How fast is it on a Mac? | One report only, on an M1 with 32 GB: "RTF" 4.64 on the Apple GPU and 308 on the CPU. Nothing for an M4. | `G/pull/138` |
| Arabic singing? | Not evaluated by the project. | section 5 |
| State in the Studio today | The provider `seed-vc` exists by name only and always answers "not installed". | `studio/providers/__init__.py` |

## 2. What the project says about running on a Mac

- The README suggests **Python 3.10** "on Windows, Mac M Series (Apple Silicon) or Linux". No
  other version is mentioned. This machine has Python 3.11.18 (the `anyspeed` environment, which
  must not be changed) and Homebrew's 3.13 and 3.15; it has no 3.10.
- Installation on a Mac is `pip install -r requirements-mac.txt`. That file asks for **PyTorch,
  torchvision and torchaudio as pre-release nightly builds**, with no version, and pins most of
  its 21 other packages to exact versions (`numpy==1.26.4`, `scipy==1.13.1`,
  `librosa==0.10.2`, `transformers==4.46.3`, `gradio==5.23.0`, `funasr==1.1.5`,
  `modelscope==1.18.1` among them). So an install made today gets whatever nightly PyTorch
  exists today, next to pins that have not moved since the project stopped, and nobody upstream
  will fix a conflict.
- The pull request that added Mac support (merged 4 March 2025) says it "Added Apple Silicon
  support (mps)". Its author measured on a **MacBook Pro M1 with 32 GB**:

  | Device | Reported "RTF" | 25 iterations took |
  |---|---|---|
  | CPU only | 308.2 | 18 to 21 minutes |
  | Apple GPU (MPS) | 4.64 | 12 to 15 seconds |

  The page does not define "RTF" and does not say which model was measured. If it means
  processing time divided by audio length, as the term usually does, a 15-second excerpt would
  take about 70 seconds on that M1 with the GPU, and the CPU alone is out of the question. The
  same pull request notes that the real-time interface stutters on a Mac. **There is no figure
  for an M4 Pro**, and none for the singing model specifically.
- Whether any step falls back from the GPU to the CPU, and whether half-precision (`--fp16`, on
  by default) works on MPS, is not stated anywhere that was read.

## 3. What a run would download

The README says the checkpoints are downloaded automatically from Hugging Face at the first
inference. For the singing path, by the sizes the hosting pages list:

| Part | Size | Licence |
|---|---|---|
| Seed-VC singing checkpoint (`…whisper_base_f0_44k…`, from `HF/Plachta/Seed-VC`) | 821 MB | GPL-3.0 |
| Whisper-small (content encoder) | 967 MB | Apache-2.0 |
| BigVGAN, 44 kHz (vocoder) | 489 MB | MIT |
| RMVPE (pitch) | 181 MB | MIT (its host repository) |
| CAMPPlus (speaker embedding) | 28 MB | Apache-2.0 |
| **Total** | **about 2.49 GB** | |

None of these is gated and no account or token is needed. The first row was checked again on
20 December (the repository lists three checkpoint variants of 821 MB each and 3.94 GB in all;
one is used); the other four sizes are from the first reading and were not re-checked.

On top of that comes the Python environment: nightly PyTorch plus those 21 packages. Its
size is unknown. For comparison only, the Studio's separation environment with stable PyTorch
and Demucs measures 810 MB.

## 4. How it would be used for a persona

Put together from the README's command line and its notes on the flags:

```bash
python inference.py --source <vocal.wav> --target <reference.wav> --output <folder> --f0-condition True --diffusion-steps 25 --semi-tone-shift 0
```

- `--f0-condition True` is the switch for singing: the output follows the source's melody.
- `--diffusion-steps` defaults to 25; the README says "use 30-50 for best quality, use 4-10 for
  fastest inference". The time per excerpt scales with this number.
- The target voice is given by a **reference recording** of 1 to 30 seconds. On the first
  reading the code was found to cut the reference at 25 seconds and to process a long source in
  windows of 30 seconds with 5 seconds of overlap; a 15-second preview fits in one window.
- The singing model works at 44,100 Hz, which is the rate of every vocal inside the Studio.

The Studio is ready for it in shape, not in substance: `seed-vc` is one of the contract's four
providers, `voice.json` has a `seed-vc` entry with `reference_audio: null` for every persona,
and `/health` reports the provider as not installed. A real adapter would be built the way the
Demucs one was (`studio/separate.py` and `separation/worker.py`): Seed-VC in its own folder and
its own environment **outside this repository**, started as a separate program for each
excerpt, with the result cached by content. Its results would be labelled `local`, never `live`
or `cached`, and would cost no credits.

## 5. What is not known

Only an install could answer these:

1. whether the requirements resolve at all on arm64 with today's nightly PyTorch, and on which
   Python (3.10 is not installed here; 3.11 is not mentioned upstream);
2. the real time for a 15-second excerpt on the M4 Pro, on the GPU, at 25 steps and at 10;
3. whether every operation runs on MPS or some fall back to the CPU;
4. **how it sounds on Arabic singing.** The project's own evaluation of singing is on Chinese
   data (the roadmap cites its `EVAL.md`; intelligibility was scored with a Chinese speech
   recogniser). No tool, free or paid, publishes results for Arabic singing (roadmap,
   section 4), so this can only be judged by listening.

Two questions are not technical:

5. **The reference voice.** A zero-shot converter makes the persona sound like whoever is on the
   reference recording. The personas are original, fictional characters and must not imitate a
   real person, so a recording of a real singer is out. The roadmap also rules out using
   ElevenLabs output as the reference, because its terms do not settle whether that is allowed.
   What remains has to be chosen by the team: for example a voice that is itself synthetic and
   clearly licensed for this, or a team member's own recording given with consent (which would
   make that persona sound like that person). Without a decision here a trial has nothing to
   convert towards.
6. **GPL-3.0.** The licence covers the code and the checkpoints. Keeping Seed-VC outside the
   repository as a separate program that the Studio merely starts is the usual way to use a GPL
   tool next to code under another licence, and it is what the roadmap already prescribes. This
   note is not legal advice; if the personas were ever distributed as a product, the question
   would need a proper answer.

## 6. What a trial would need

All of it needs the project owner's approval first, because it is a download of several
gigabytes:

1. a folder outside the repository, with a clone of the archived Seed-VC repository at a noted
   commit;
2. its own Python environment (never the `anyspeed` environment), most likely with Python 3.10
   installed for the purpose: about 2.49 GB of weights plus an environment of unknown size.
   The laptop has 453 GB free, so space is not the obstacle;
3. a reference recording that passes point 5 above, and one or two of the team's own
   unaccompanied takes as the source, in Arabic and in English;
4. a fixed measurement: install result, seconds per 15-second excerpt at 25 and at 10 steps,
   GPU or CPU per stage, and a listening comparison against the local timbre change and, once it
   exists, against an ElevenLabs conversion of the same take;
5. a time limit. Half a day is enough to learn whether it installs and how it sounds; if the
   install does not resolve within that time, the trial has its answer.

No money is involved at any point, and no credits.

## 7. The decision for the project owner

| Option | What it means |
|---|---|
| **A. Not now** (the state today) | `seed-vc` stays a named placeholder. The only free voice is the local timbre change, which is not voice conversion. Costs nothing. |
| **B. A time-boxed trial, outside the repository** | The downloads and steps of section 6. Result: a measured answer to section 5, and no change to this repository. |
| **C. Trial, then an adapter** | If B is convincing: a `seed-vc` provider behind the existing interface, built like the Demucs adapter. More work, and a dependency on an archived project. |

Recommendation: stay with **A** until the first ElevenLabs listening test, as the roadmap
planned ("a drop-in second provider if the Phase 3 listening test shows ElevenLabs is weak on
Arabic melisma"). Move to **B** in either of two cases: that test disappoints on Arabic, or the
ElevenLabs account is still not available when the demo pack has to be made, because then
Seed-VC is the only way to show a real voice conversion at all. In both cases the reference
voice (section 5, point 5) has to be decided before anything is downloaded.
