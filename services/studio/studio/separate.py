"""Vocal separation: song -> vocals, drums, bass, other.

The contract's signature is ``Separator.separate(mix, sample_rate) -> dict[str, ndarray]``.

Two implementations:

- ``PassThroughSeparator`` treats its input as a clean, unaccompanied vocal. It is right for the
  team's own a-cappella recordings and for the built-in test tones, and it is what a song falls
  back to when real separation is not installed.
- ``DemucsSeparator`` runs Demucs (``htdemucs``) on a song. PyTorch and Demucs are large, so they do
  not live in the Studio's own virtualenv: they are installed into a second one,
  ``services/studio/.venv-separation``, and the Studio starts ``separation/worker.py`` there as a
  separate process for each song excerpt. The Studio itself never imports torch.

Separated stems are kept in a content-addressed cache (``var/stems``): the same excerpt is never
separated twice, and, because the voice stage's cache key depends on the vocal's bytes, an
identical request keeps finding its earlier conversion.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np
import soundfile as sf

from . import audio

log = logging.getLogger("studio.separate")

STEMS = ("vocals", "drums", "bass", "other")
WORKER = Path(__file__).resolve().parents[1] / "separation" / "worker.py"
PROTOCOL = 1                                    # of the worker's command line and its JSON answer
_MODEL = re.compile(r"^[A-Za-z0-9_]{1,40}$")


class SeparationError(RuntimeError):
    """Separation was asked for and could not be done. The message is fit to show to the presenter."""


@runtime_checkable
class Separator(Protocol):
    name: str            # what GET /health reports for the "separate" stage
    heavy: bool          # True when separating takes real computing (estimates then do not run it)
    separates: bool      # False for the pass-through, which only passes its input on as the vocal

    def available(self) -> bool: ...

    def separate(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray]: ...


class PassThroughSeparator:
    """Treats the input as a clean, unaccompanied vocal. The other stems are silence."""

    name = "pass-through"
    heavy = False
    separates = False

    def available(self) -> bool:
        return True

    def unavailable_reason(self) -> str | None:
        return None

    def separate(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray]:
        vocal = np.ascontiguousarray(np.asarray(mix, dtype=np.float32).reshape(-1))
        silence = np.zeros_like(vocal)
        return {"vocals": vocal, "drums": silence, "bass": silence.copy(), "other": silence.copy()}


class DemucsSeparator:
    """Demucs in its own environment, behind the contract's signature.

    ``python`` is the interpreter of the separation environment, ``models_dir`` the folder the
    weights were fetched into (``worker.py fetch``), ``cache_dir`` where stems are kept. Nothing is
    downloaded while separating: without the weights' marker file the separator reports itself
    unavailable and says what to run.
    """

    heavy = True
    separates = True

    def __init__(self, *, python: Path, models_dir: Path, cache_dir: Path, work_dir: Path, model: str = "htdemucs", threads: int = 4,
                 timeout_s: float = 600.0, device: str = "cpu", worker: Path = WORKER):
        if not _MODEL.match(model):
            raise ValueError("the separation model is a plain name such as 'htdemucs'")
        self.python, self.worker = Path(python), Path(worker)
        self.models_dir, self.cache_dir, self.work_dir = Path(models_dir), Path(cache_dir), Path(work_dir)
        self.model, self.threads, self.timeout_s, self.device = model, max(1, int(threads)), float(timeout_s), device
        self.name = f"demucs {model}"

    # ---- availability

    @property
    def marker(self) -> Path:
        return self.models_dir / f"{self.model}.json"

    def unavailable_reason(self) -> str | None:
        # These sentences reach performance.json and the stage, so they carry no path of this machine.
        if not self.python.is_file():
            return "the separation environment is not installed"
        if not self.worker.is_file():
            return "the separation worker script is missing"
        try:
            marker = json.loads(self.marker.read_text(encoding="utf-8"))
            files = marker["files"]
        except (OSError, ValueError, KeyError, TypeError):
            return f"the {self.model} weights are not installed (run the worker's 'fetch' command once)"
        for entry in files:
            path = self.models_dir / str(entry.get("path", ""))
            if not path.is_file() or path.stat().st_size != entry.get("bytes"):
                return f"a weights file of {self.model} is missing or has changed ({path.name})"
        return None

    def available(self) -> bool:
        return self.unavailable_reason() is None

    # ---- the cache of stems

    def key(self, mix: np.ndarray, sample_rate: int) -> str:
        digest = hashlib.sha256()
        digest.update(f"demucs-stems/{PROTOCOL}/{self.model}/{int(sample_rate)}/".encode())
        digest.update(np.ascontiguousarray(np.asarray(mix, dtype=np.float32).reshape(-1)).tobytes())
        return digest.hexdigest()

    def _folder(self, key: str) -> Path:
        return self.cache_dir / key[:2] / key

    def _load(self, folder: Path, length: int, sample_rate: int) -> dict[str, np.ndarray] | None:
        if not (folder / "meta.json").is_file():
            return None
        stems: dict[str, np.ndarray] = {}
        try:
            for name in STEMS:
                samples, rate = sf.read(str(folder / f"{name}.wav"), dtype="float32", always_2d=True)
                mono = samples.mean(axis=1)
                if rate != sample_rate:
                    mono = audio.resample(mono, rate, sample_rate)
                stems[name] = audio.fit_length(mono.astype(np.float32), length)
        except (OSError, RuntimeError, ValueError):
            return None
        return stems

    def cached(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray] | None:
        """The stems of ``mix`` if it has been separated before, without separating anything."""
        mix = np.asarray(mix, dtype=np.float32).reshape(-1)
        return self._load(self._folder(self.key(mix, sample_rate)), len(mix), sample_rate)

    # ---- separating

    def separate(self, mix: np.ndarray, sample_rate: int) -> dict[str, np.ndarray]:
        mix = np.ascontiguousarray(np.asarray(mix, dtype=np.float32).reshape(-1))
        if not len(mix):
            raise SeparationError("there is nothing to separate")
        folder = self._folder(self.key(mix, sample_rate))
        stems = self._load(folder, len(mix), sample_rate)
        if stems is not None:
            return stems
        reason = self.unavailable_reason()
        if reason is not None:
            raise SeparationError(reason)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        staging = self.work_dir / f"separate-{uuid.uuid4().hex}"
        staging.mkdir()
        try:
            source = staging / "mix.wav"
            sf.write(str(source), mix, sample_rate, format="WAV", subtype="FLOAT")
            answer = self._run(source, staging / "stems")
            produced = staging / "stems"
            for name in STEMS:
                if not (produced / f"{name}.wav").is_file():
                    raise SeparationError(f"the separation worker returned no {name} stem")
            meta = {"model": self.model, "sample_rate": sample_rate, "seconds": len(mix) / sample_rate, "protocol": PROTOCOL,
                    "worker": {k: answer.get(k) for k in ("elapsed_s", "device", "threads", "torch", "demucs")}}
            (produced / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
            folder.parent.mkdir(parents=True, exist_ok=True)
            try:
                produced.rename(folder)                       # written once; a second writer of the same key loses quietly
            except OSError:
                if not (folder / "meta.json").is_file():
                    raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        # Always answer from the cache files, so a first run and a later cache hit give the same samples.
        stems = self._load(folder, len(mix), sample_rate)
        if stems is None:
            raise SeparationError("the separated stems could not be read back")
        return stems

    def _run(self, source: Path, out_dir: Path) -> dict:
        command = [str(self.python), str(self.worker), "separate", "--input", str(source), "--output-dir", str(out_dir),
                   "--model", self.model, "--models-dir", str(self.models_dir), "--threads", str(self.threads), "--device", self.device]
        env = {name: value for name, value in os.environ.items() if name in ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")}
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
            env[name] = str(self.threads)
        env["PYTHONNOUSERSITE"] = "1"                         # the worker sees its own environment and nothing else
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=self.timeout_s, env=env, cwd=str(self.worker.parent),
                                  stdin=subprocess.DEVNULL, check=False)
        except subprocess.TimeoutExpired:
            raise SeparationError(f"separation took longer than {self.timeout_s:.0f} s and was stopped") from None
        except OSError as exc:
            raise SeparationError(f"the separation worker could not be started ({type(exc).__name__})") from None
        answer: dict | None = None
        for line in reversed(done.stdout.strip().splitlines()):
            try:
                candidate = json.loads(line)
            except ValueError:
                continue
            if isinstance(candidate, dict):
                answer = candidate
                break
        if done.returncode != 0 or answer is None or answer.get("ok") is not True:
            detail = (answer or {}).get("error") if isinstance(answer, dict) else None
            log.warning("separation worker failed (exit %s): %s | %s", done.returncode, detail or "no answer",
                        done.stderr.strip()[-400:] or "no error output")       # the console gets the detail; the warning does not
            raise SeparationError(str(detail) if detail else f"the separation worker failed (exit {done.returncode})")
        return answer


def build_separator(settings) -> Separator:
    """The separator for songs.

    ``STUDIO_SEPARATOR`` is ``auto`` (the default) or ``demucs``: Demucs, which reports itself
    unavailable, with the reason, until its environment and weights are installed; or
    ``pass-through``: never separate. Availability is asked again for every song, so installing
    the environment needs no restart.
    """
    if settings.separator == "pass-through":
        return PassThroughSeparator()
    return DemucsSeparator(python=settings.separation_python, models_dir=settings.models_dir, cache_dir=settings.stems_dir,
                           work_dir=settings.work_dir, model=settings.separation_model, threads=settings.separation_threads,
                           timeout_s=settings.separation_timeout_s, device=settings.separation_device)


def label(separator: Separator) -> str:
    """What ``GET /health`` reports for the ``separate`` stage: the implementation songs get right now."""
    return separator.name if separator.separates and separator.available() else PassThroughSeparator.name
