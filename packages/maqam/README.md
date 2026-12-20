# maqam

Recolours a sung melody to the intervals of an Arabic maqam: Nahawand, Hijaz, Rast, Bayati or
Saba. Each note keeps its place in the scale and its octave; the size of the steps changes.
Vibrato and ornaments are kept, and so are the formants, so the voice stays the same voice.

This is Phase 5 of the AnySpeed persona studio. What it does, how, what was measured and what it
cannot do are in [docs/MAQAM_ENGINE.md](../../docs/MAQAM_ENGINE.md). The functions and types it
must offer are fixed by [docs/STUDIO_CONTRACT.md](../../docs/STUDIO_CONTRACT.md), section 4.

## Set up

The package needs NumPy, SciPy and [pyworld](https://github.com/JeremyCCHsu/Python-Wrapper-for-World-Vocoder)
(the WORLD vocoder). pyworld has no ready-built wheel for every platform; where it has none, pip
compiles it, which needs a C++ compiler and takes about half a minute. No model weights are
downloaded.

```bash
cd packages/maqam
python3.11 -m venv .venv          # on the project machine: the anyspeed environment's python, used only to create the virtualenv
.venv/bin/pip install numpy scipy pyworld soundfile pytest
echo "$(cd ../contracts && pwd)" > "$(.venv/bin/python -c 'import site; print(site.getsitepackages()[0])')/anyspeed_contracts_checkout.pth"
```

The last line makes the sibling `packages/contracts` importable without installing it (an
editable install would write an `egg-info` folder into that package, which this phase does not own).

## Use

```python
import maqam

result = maqam.retune(vocal, 44100, "rast")            # vocal: mono float32 in -1..1
result.audio                # the same length and rate as the vocal
result.tonic_hz             # detected; pass tonic_hz=... to override it
result.within_15_cents      # share of note centres, measured in the result, within 15 cents of their degree
result.warnings             # read these: a doubtful tonic is reported here

# five maqamat from one analysis (the analysis is the slow part)
analysis = maqam.analyse(vocal, 44100)
previews = {m.id: maqam.apply(analysis, m.id) for m in maqam.list_maqamat()}
fixed = maqam.retonic(analysis, tonic_hz=146.8)        # the user corrected the tonic: no second analysis
fixed = maqam.retonic(analysis, tonic_hz=maqam.parse_tonic("D"))   # or by note name (any octave); "146.8" works too
```

## Command line

```bash
.venv/bin/python -m maqam list --flavour egyptian
.venv/bin/python -m maqam demo --out out/demo.wav                                  # a synthesised test vocal
.venv/bin/python -m maqam retune out/demo.wav --maqam rast --out out/rast.wav --drone out/drone.wav
.venv/bin/python -m maqam retune out/demo.wav --maqam bayati --flavour egyptian --tonic-hz 146.83 --out out/bayati.wav
.venv/bin/python -m maqam retune out/demo.wav --maqam rast --tonic D --out out/rast.wav       # the tonic by name
.venv/bin/python -m maqam report out/rast.wav --maqam rast                          # where every note centre lies
```

## Test

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 .venv/bin/python -m pytest -q     # about 50 s, one thread
.venv/bin/python scripts/evaluate.py --quick             # a small subset of the evaluation, under a minute
.venv/bin/python scripts/evaluate.py --jobs 4            # the full evaluation: writes results/evaluation.md and .json
```

The tests need nothing but this package and `packages/contracts`: no network, no other phase, no
recording. Every test vocal is synthesised by `maqam/synth.py`, so the notes it contains are known
exactly.

## Layout

| file | what |
|---|---|
| `maqam/data/maqamat.json` | The interval tables: five maqamat, four named flavours, each row with its source. |
| `maqam/specs.py` | Reads the tables into `MaqamSpec` objects. |
| `maqam/pitch.py` | Pitch tracking: Harvest and StoneMask (WORLD), and a NumPy YIN used as an independent check. |
| `maqam/notes.py` | Cents curve, note segmentation, note centres. |
| `maqam/tonic.py` | Tonic and source-scale detection. |
| `maqam/mapping.py` | Degree mapping and the per-frame shift curve. |
| `maqam/resynth.py` | WORLD analysis and resynthesis with the envelope unchanged. |
| `maqam/engine.py` | `analyse`, `apply`, `retonic`, `retune`. |
| `maqam/drone.py` | The optional tonic-and-fifth drone. |
| `maqam/report.py`, `maqam/cli.py` | The note-centre report and the command line. |
| `maqam/synth.py`, `maqam/checks.py` | The synthesised test voice, and the measurements made from outside the engine. |
| `scripts/evaluate.py`, `results/` | The fuller evaluation and what it wrote. |
