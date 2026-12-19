"""Vocal separation with Demucs, run in its own environment.

The Studio service does not import PyTorch. It starts this script with the Python of
``services/studio/.venv-separation`` (see ``requirements-separation.txt``) once per song excerpt:

    python worker.py fetch    --models-dir DIR [--model htdemucs]
    python worker.py separate --input mix.wav --output-dir DIR --models-dir DIR [--model htdemucs]
                              [--threads 4] [--device cpu|mps]
    python worker.py info     --models-dir DIR [--model htdemucs]

``fetch`` is the only command that uses the network: it downloads the model's weights once, from
the address Demucs itself publishes them at, into ``DIR`` and writes ``DIR/<model>.json`` with the
files' sizes and SHA-256. ``separate`` never downloads: without that marker it stops with an error.

The last line each command prints is one JSON object: ``{"ok": true, ...}`` or
``{"ok": false, "error": "..."}`` (exit status 1). This file imports nothing from the Studio.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

PROTOCOL = 1
STEMS = ("vocals", "drums", "bass", "other")


def _say(payload: dict) -> int:
    print(json.dumps(payload), flush=True)
    return 0 if payload.get("ok") else 1


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _versions() -> dict:
    import demucs
    import torch
    return {"torch": torch.__version__, "demucs": getattr(demucs, "__version__", "unknown"), "python": sys.version.split()[0]}


def _marker(models_dir: Path, model: str) -> Path:
    return models_dir / f"{model}.json"


def _weights_ok(models_dir: Path, model: str) -> str | None:
    """None when the marker and every file it lists are in place, else what is wrong."""
    try:
        files = json.loads(_marker(models_dir, model).read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        return f"the {model} weights are not installed: run 'worker.py fetch' once"
    for entry in files:
        path = models_dir / str(entry.get("path", ""))
        if not path.is_file() or path.stat().st_size != entry.get("bytes"):
            return f"a weights file of {model} is missing or has changed ({path.name})"
    return None


def fetch(args: argparse.Namespace) -> int:
    models_dir = Path(args.models_dir).resolve()
    models_dir.mkdir(parents=True, exist_ok=True)
    os.environ["TORCH_HOME"] = str(models_dir)
    from demucs.pretrained import get_model
    started = time.time()
    get_model(args.model)                                   # downloads into TORCH_HOME/hub/checkpoints on first use
    files = [{"path": str(path.relative_to(models_dir)), "bytes": path.stat().st_size, "sha256": _sha256(path)}
             for path in sorted((models_dir / "hub" / "checkpoints").glob("*.th"))]
    if not files:
        return _say({"ok": False, "error": "no weights file was downloaded"})
    marker = {"model": args.model, "protocol": PROTOCOL, "files": files, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              **_versions()}
    _marker(models_dir, args.model).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
    return _say({"ok": True, "model": args.model, "files": files, "bytes": sum(f["bytes"] for f in files),
                 "elapsed_s": round(time.time() - started, 2), **_versions()})


def info(args: argparse.Namespace) -> int:
    models_dir = Path(args.models_dir).resolve()
    import torch
    return _say({"ok": True, "protocol": PROTOCOL, "model": args.model, "weights": _weights_ok(models_dir, args.model) or "installed",
                 "mps_available": bool(torch.backends.mps.is_available()), "threads": torch.get_num_threads(), **_versions()})


def separate(args: argparse.Namespace) -> int:
    models_dir = Path(args.models_dir).resolve()
    problem = _weights_ok(models_dir, args.model)
    if problem is not None:
        return _say({"ok": False, "error": problem})
    os.environ["TORCH_HOME"] = str(models_dir)
    try:
        os.nice(10)                                         # separation should not make the laptop sluggish
    except OSError:
        pass

    import numpy as np
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    def _no_download(*_args, **_kwargs):
        raise RuntimeError("separation may not download anything; run 'worker.py fetch' first")

    torch.hub.download_url_to_file = _no_download           # belt and braces: the marker said the files are there
    torch.set_num_threads(max(1, args.threads))
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    started = time.time()
    samples, rate = sf.read(args.input, dtype="float32", always_2d=True)       # (frames, channels)
    if not len(samples):
        return _say({"ok": False, "error": "the input is empty"})
    model = get_model(args.model)
    model.eval()
    wav = torch.from_numpy(np.ascontiguousarray(samples.T))                    # (channels, frames)
    channels = int(getattr(model, "audio_channels", 2))
    if wav.shape[0] == 1 and channels > 1:
        wav = wav.repeat(channels, 1)
    elif wav.shape[0] > channels:
        wav = wav[:channels]
    model_rate = int(model.samplerate)
    if rate != model_rate:
        import julius
        wav = julius.resample_frac(wav, rate, model_rate)
    device = args.device if (args.device != "mps" or torch.backends.mps.is_available()) else "cpu"
    reference = wav.mean(0)
    mean, std = reference.mean(), reference.std()
    if float(std) < 1e-8:                                   # silence in, silence out
        sources = torch.zeros(len(model.sources), *wav.shape)
    else:
        with torch.no_grad():
            # shifts=0: no random time shifts, so the same input gives the same stems
            sources = apply_model(model, ((wav - mean) / std)[None], device=device, shifts=0, split=True, overlap=0.25,
                                  progress=False, num_workers=0)[0]
        sources = sources.cpu() * std + mean
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = list(model.sources)
    missing = [name for name in STEMS if name not in names]
    if missing:
        return _say({"ok": False, "error": f"the model {args.model} has no {', '.join(missing)} source"})
    frames = samples.shape[0]
    for name in STEMS:
        stem = sources[names.index(name)]
        if rate != model_rate:
            import julius
            stem = julius.resample_frac(stem, model_rate, rate)
        mono = stem.mean(0).numpy().astype("float32")
        if len(mono) < frames:
            mono = np.pad(mono, (0, frames - len(mono)))
        sf.write(str(out_dir / f"{name}.wav"), mono[:frames], rate, format="WAV", subtype="FLOAT")
    return _say({"ok": True, "protocol": PROTOCOL, "model": args.model, "sources": list(STEMS), "sample_rate": rate,
                 "seconds": round(frames / rate, 3), "elapsed_s": round(time.time() - started, 2), "device": device,
                 "threads": torch.get_num_threads(), **_versions()})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Demucs worker of the AnySpeed Studio")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run in (("fetch", fetch), ("info", info), ("separate", separate)):
        sub = commands.add_parser(name)
        sub.add_argument("--models-dir", required=True)
        sub.add_argument("--model", default="htdemucs")
        sub.set_defaults(run=run)
        if name == "separate":
            sub.add_argument("--input", required=True)
            sub.add_argument("--output-dir", required=True)
            sub.add_argument("--threads", type=int, default=4)
            sub.add_argument("--device", choices=("cpu", "mps"), default="cpu")
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except Exception as exc:                                # noqa: BLE001 - the Studio needs one clear line, not a traceback
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return _say({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})


if __name__ == "__main__":
    sys.exit(main())
