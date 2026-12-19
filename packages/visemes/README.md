# anyspeed-visemes

Mouth shapes and expression cues from a sung vocal: the viseme stage of the persona studio
([`docs/STUDIO_CONTRACT.md`](../../docs/STUDIO_CONTRACT.md), section 4).

```python
import visemes
viseme_track, expression_track = visemes.analyse(vocal, sample_rate, pitch=None)
```

`vocal` is a mono float array in −1..1; `pitch` is the maqam engine's `PitchTrack` when there is
one. NumPy is the only dependency. What the classifier does and cannot do is described in
[`docs/AVATARS.md`](../../docs/AVATARS.md) and at the top of `visemes/analyser.py`.

```bash
# its own virtualenv, made with the anyspeed environment's Python (nothing is installed into that environment)
/Applications/anaconda3/envs/anyspeed/bin/python -m venv packages/visemes/.venv
packages/visemes/.venv/bin/pip install "numpy>=1.24" "pytest>=7"

packages/visemes/.venv/bin/python -m pytest -q packages/visemes          # tests: synthesised vowels, silence
packages/visemes/.venv/bin/python packages/visemes/scripts/make_samples.py    # the Stage page's sample performances
```

`visemes/synth.py` is a small formant synthesiser. It gives the tests audio whose content is known
exactly, and it sings the development samples in `apps/web/public/stage/samples` (labelled `mock`).
`samples/truth/` holds what each sample contains, phoneme by phoneme, for the timing measurement.
