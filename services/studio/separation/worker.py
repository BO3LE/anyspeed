"""Vocal separation with Demucs, run in its own environment.

The Studio service does not import PyTorch. It starts this script with the Python of
``services/studio/.venv-separation`` (see ``requirements-separation.txt``) once per song excerpt:

    python worker.py fetch    --models-dir DIR [--model htdemucs] [--revision SHA]
    python worker.py separate --input mix.wav --output-dir DIR --models-dir DIR [--model htdemucs]
                              [--threads 4] [--device cpu|mps]
    python worker.py info     --models-dir DIR [--model htdemucs]

``fetch`` is the only command that uses the network. It downloads the model's weights once, as
safetensors files, from the Hugging Face repository the Demucs author publishes them in
(``adefossez/HTDemucs`` for ``htdemucs``; the same place Demucs itself looks first), into
``DIR/<model>/``, and writes ``DIR/<model>.json`` with the revision and each file's size and
SHA-256. No account or token is used or sent.

``separate`` never uses the network: it refuses every socket, checks the files against the marker,
and stops with an error if the weights are not there. It also refuses a weights file that names
any class other than Demucs' own models.

The last line each command prints is one JSON object: ``{"ok": true, ...}`` or
``{"ok": false, "error": "..."}`` (exit status 1). This file imports nothing from the Studio.
Written against Demucs 4.1.0.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

PROTOCOL = 1
STEMS = ("vocals", "drums", "bass", "other")
HF_NAMESPACE = "adefossez"                      # the Demucs author's namespace, the default in demucs.hf
# A weights file names the class to build. Only Demucs' own model classes are accepted.
ALLOWED_CLASSES = ("demucs.htdemucs.HTDemucs", "demucs.hdemucs.HDemucs", "demucs.demucs.Demucs")
_MODEL = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_SIGNATURE = re.compile(r"^[0-9a-f]{8}$")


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
    from importlib.metadata import version

    import torch
    return {"torch": torch.__version__, "demucs": version("demucs"), "python": sys.version.split()[0]}


def _marker(models_dir: Path, model: str) -> Path:
    return models_dir / f"{model}.json"


def _weights_problem(models_dir: Path, model: str, *, verify: bool = False) -> str | None:
    """None when the marker and every file it lists are in place (and, with ``verify``, unchanged), else what is wrong."""
    try:
        files = json.loads(_marker(models_dir, model).read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        return f"the {model} weights are not installed: run 'worker.py fetch' once"
    for entry in files:
        path = models_dir / str(entry.get("path", ""))
        if not path.is_file() or path.stat().st_size != entry.get("bytes"):
            return f"a weights file of {model} is missing or has changed ({path.name})"
        if verify and _sha256(path) != entry.get("sha256"):
            return f"a weights file of {model} does not match its recorded SHA-256 ({path.name})"
    return None


def _no_network() -> None:
    """Separation is a local computation. Any attempt to open a connection is an error."""
    import socket

    def refuse(*_args, **_kwargs):
        raise OSError("the separation worker does not use the network")

    socket.socket.connect = refuse
    socket.socket.connect_ex = refuse
    socket.create_connection = refuse
    socket.getaddrinfo = refuse


def _load(models_dir: Path, name: str):
    """Build the model from the local files, the way ``demucs.hf.get_hf_model`` does from the hub."""
    import yaml
    from demucs.apply import BagOfModels
    from demucs.hf import load_safetensors_model
    from safetensors import safe_open

    folder = models_dir / name
    bag = yaml.safe_load((folder / f"{name}.yaml").read_text(encoding="utf-8"))
    models = []
    for signature in bag["models"]:
        if not _SIGNATURE.match(str(signature)):
            raise RuntimeError(f"unexpected model signature in {name}.yaml")
        path = folder / f"{signature}.safetensors"
        with safe_open(str(path), framework="pt") as handle:
            metadata = handle.metadata() or {}
        if metadata.get("klass") not in ALLOWED_CLASSES or "structure" in metadata:
            raise RuntimeError(f"{path.name} does not describe a plain Demucs model; it is not loaded")
        models.append(load_safetensors_model(path))
    model = BagOfModels(models, bag.get("weights"), bag.get("segment"))
    model.eval()
    return model


def fetch(args: argparse.Namespace) -> int:
    models_dir = Path(args.models_dir).resolve()
    folder = models_dir / args.model
    folder.mkdir(parents=True, exist_ok=True)
    # Before huggingface_hub is imported: keep its cache in the Studio's folder, send no telemetry and no token.
    os.environ["HF_HOME"] = str(models_dir / ".hf")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    for name in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
        os.environ.pop(name, None)

    import yaml
    from demucs.hf import hf_repo_name
    from huggingface_hub import HfApi, hf_hub_download

    started = time.time()
    repo_id = f"{HF_NAMESPACE}/{hf_repo_name(args.model)}"
    revision = args.revision or HfApi(token=False).model_info(repo_id).sha      # pin exactly what is fetched
    bag_file = hf_hub_download(repo_id, f"{args.model}.yaml", revision=revision, local_dir=folder, token=False)
    bag = yaml.safe_load(Path(bag_file).read_text(encoding="utf-8"))
    names = [f"{args.model}.yaml"]
    for signature in bag["models"]:
        if not _SIGNATURE.match(str(signature)):
            return _say({"ok": False, "error": f"unexpected model signature in {args.model}.yaml"})
        hf_hub_download(repo_id, f"{signature}.safetensors", revision=revision, local_dir=folder, token=False)
        names.append(f"{signature}.safetensors")
    files = [{"path": f"{args.model}/{name}", "bytes": (folder / name).stat().st_size, "sha256": _sha256(folder / name)} for name in names]
    model = _load(models_dir, args.model)                    # the files must build a model before they are marked as installed
    marker = {"model": args.model, "protocol": PROTOCOL, "source": f"https://huggingface.co/{repo_id}", "revision": revision,
              "files": files, "sources": list(model.sources), "sample_rate": int(model.samplerate),
              "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **_versions()}
    _marker(models_dir, args.model).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
    return _say({"ok": True, "model": args.model, "source": marker["source"], "revision": revision, "files": files,
                 "bytes": sum(f["bytes"] for f in files), "elapsed_s": round(time.time() - started, 2), **_versions()})


def info(args: argparse.Namespace) -> int:
    models_dir = Path(args.models_dir).resolve()
    import torch
    return _say({"ok": True, "protocol": PROTOCOL, "model": args.model,
                 "weights": _weights_problem(models_dir, args.model, verify=True) or "installed",
                 "mps_available": bool(torch.backends.mps.is_available()), "threads": torch.get_num_threads(), **_versions()})


def separate(args: argparse.Namespace) -> int:
    _no_network()
    models_dir = Path(args.models_dir).resolve()
    problem = _weights_problem(models_dir, args.model, verify=True)
    if problem is not None:
        return _say({"ok": False, "error": problem})
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        os.nice(10)                                         # separation should not make the laptop sluggish
    except OSError:
        pass

    import numpy as np
    import soundfile as sf
    import torch
    from demucs.apply import apply_model

    torch.set_num_threads(max(1, args.threads))
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    started = time.time()
    samples, rate = sf.read(args.input, dtype="float32", always_2d=True)       # (frames, channels)
    frames = samples.shape[0]
    if not frames:
        return _say({"ok": False, "error": "the input is empty"})
    model = _load(models_dir, args.model)
    names = list(model.sources)
    missing = [name for name in STEMS if name not in names]
    if missing:
        return _say({"ok": False, "error": f"the model {args.model} has no {', '.join(missing)} source"})
    loaded = time.time()

    wav = torch.from_numpy(np.ascontiguousarray(samples.T))                    # (channels, frames)
    channels = int(model.audio_channels)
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
        sources = torch.zeros(len(names), *wav.shape)
    else:
        with torch.no_grad():
            # shifts=0: no random time shifts, so the same input gives the same stems
            sources = apply_model(model, ((wav - mean) / std)[None], device=device, shifts=0, split=True, overlap=0.25,
                                  progress=False, num_workers=0)[0]
        sources = sources.cpu() * std + mean
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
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
                 "seconds": round(frames / rate, 3), "elapsed_s": round(time.time() - started, 2),
                 "load_s": round(loaded - started, 2), "device": device, "threads": torch.get_num_threads(), **_versions()})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Demucs worker of the AnySpeed Studio")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run in (("fetch", fetch), ("info", info), ("separate", separate)):
        sub = commands.add_parser(name)
        sub.add_argument("--models-dir", required=True)
        sub.add_argument("--model", default="htdemucs")
        sub.set_defaults(run=run)
        if name == "fetch":
            sub.add_argument("--revision", default=None, help="a commit of the weights repository (default: its current one)")
        if name == "separate":
            sub.add_argument("--input", required=True)
            sub.add_argument("--output-dir", required=True)
            sub.add_argument("--threads", type=int, default=4)
            sub.add_argument("--device", choices=("cpu", "mps"), default="cpu")
    args = parser.parse_args(argv)
    if not _MODEL.match(args.model):
        return _say({"ok": False, "error": "the model is a plain name such as 'htdemucs'"})
    try:
        return args.run(args)
    except Exception as exc:                                # noqa: BLE001 - the Studio needs one clear line, not a traceback
        # The full text goes to stderr, which the Studio logs. The answer names only the kind of error: it can end
        # up in a performance's warnings, and an exception's own text may hold a path of this machine.
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return _say({"ok": False, "error": f"the separation failed unexpectedly ({type(exc).__name__})"})


if __name__ == "__main__":
    sys.exit(main())
