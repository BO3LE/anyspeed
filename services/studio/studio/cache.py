"""Content-addressed cache of converted vocals.

Contract, section 6: the key is the SHA-256 of (vocal audio, provider, model, voice id, mode, seed,
parameters). An entry is written once and never replaced, so an identical request can never cause
a second conversion.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

_KEY = re.compile(r"^[0-9a-f]{64}$")


def conversion_key(*, audio_sha256: str, provider: str, model: str | None, voice_id: str | None, mode: str | None,
                   seed: int, parameters: Mapping[str, Any]) -> str:
    """SHA-256 over everything that decides what a conversion sounds like."""
    payload = {"audio_sha256": audio_sha256, "provider": provider, "model": model, "voice_id": voice_id, "mode": mode,
               "seed": int(seed), "parameters": dict(parameters)}
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CacheEntry:
    key: str
    audio_path: Path
    meta: dict


class ConversionCache:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _folder(self, key: str) -> Path:
        if not _KEY.match(key):
            raise ValueError("a cache key is 64 lowercase hex characters")
        return self.root / key[:2] / key

    def get(self, key: str) -> CacheEntry | None:
        folder = self._folder(key)
        meta_file = folder / "meta.json"
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        audio = folder / str(meta.get("file", ""))
        if not meta.get("file") or not audio.is_file():
            return None
        return CacheEntry(key, audio, meta)

    def put(self, key: str, audio_file: Path, meta: Mapping[str, Any]) -> CacheEntry:
        """Store ``audio_file`` under ``key``. If the key is already there, the existing entry wins."""
        existing = self.get(key)
        if existing is not None:
            return existing
        folder = self._folder(key)
        folder.parent.mkdir(parents=True, exist_ok=True)
        staging = folder.parent / f".staging-{uuid.uuid4().hex}"
        staging.mkdir()
        try:
            name = "audio" + Path(audio_file).suffix.lower()
            shutil.copyfile(audio_file, staging / name)
            record = dict(meta)
            record.update({"key": key, "file": name})
            (staging / "meta.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            try:
                os.rename(staging, folder)
            except OSError:
                if self.get(key) is None:          # not a lost race: a real failure
                    raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        entry = self.get(key)
        if entry is None:
            raise OSError(f"the cache entry {key} could not be written")
        return entry
