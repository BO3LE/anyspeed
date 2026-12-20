#!/usr/bin/env python
"""Listening samples for docs/LISTENING_EVAL.md: a few library songs through the Studio, each in a few
maqamat, with the local voice only. Nothing is sent anywhere and no credits can be spent: the Studio is
built here with live conversion off, no API key and the ``local-dsp`` provider.

    services/studio/.venv/Scripts/python packages/maqam/scripts/listening_samples.py      # Windows
    services/studio/.venv/bin/python packages/maqam/scripts/listening_samples.py          # macOS, Linux

Writes ``packages/maqam/out/listening/`` (git-ignored): per song ``original.wav`` (the unchanged 15 s)
and ``<maqam>.wav`` (the Studio's performance), and ``samples.json`` with what the engine reported and
three checks per sample: the melody's path (every move between neighbouring notes of 50 cents or more
keeps its direction), clipping (peak of the written audio), and how many notes landed within 15 cents
of the degree they were sent to.
"""
from __future__ import annotations

import json
import math
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "services" / "studio"))

import numpy as np  # noqa: E402

import maqam  # noqa: E402
from studio import audio  # noqa: E402
from studio.app import build_studio  # noqa: E402
from studio.config import Settings  # noqa: E402
from studio.pipeline import PerformanceRequest, run_performance  # noqa: E402

# Songs whose licence allows changes, with singing in most of the window, and on which the engine's tonic
# agreed between two windows of the preview and with the key read from the mix (scripts/tonic_eval.py).
# That makes them the most promising, not typical.
SONGS = ("017602", "010567", "003957")
MAQAMAT = ("rast", "bayati", "hijaz")
PERSONA = "layan"
OUT = HERE / "out" / "listening"


def path_kept(before: list, after: list) -> tuple[int, int]:
    """(moves of 50 cents or more between neighbouring notes, how many of them keep their direction)."""
    after_by_start = {round(n.start_s, 4): n for n in after}
    pairs = [(a, b) for a, b in zip(before, before[1:]) if abs(b.cents - a.cents) >= 50.0]
    kept = 0
    for a, b in pairs:
        a2, b2 = after_by_start.get(round(a.start_s, 4)), after_by_start.get(round(b.start_s, 4))
        if a2 is not None and b2 is not None and math.isfinite(a2.cents) and math.isfinite(b2.cents):
            kept += (b2.cents - a2.cents) * (b.cents - a.cents) > 0
    return len(pairs), kept


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data_dir = Path(tempfile.mkdtemp(prefix="listening-studio-", dir=OUT))
    settings = Settings.load({"STUDIO_DATA_DIR": str(data_dir), "STUDIO_OUTPUT_FORMAT": "wav"}, env_file=None)
    assert not settings.live, "live conversion must be off here"
    studio, personas, _ = build_studio(settings)
    singing = json.loads((REPO / "services" / "studio" / "studio" / "singing.json").read_text(encoding="utf-8"))["tracks"]
    report = {"persona": PERSONA, "provider": "local-dsp", "songs": []}
    for k, track_id in enumerate(SONGS):
        start = float(singing[track_id]["start_s"])
        song_dir = OUT / track_id
        song_dir.mkdir(exist_ok=True)
        row = studio.sources.library.require_changes_allowed(track_id)       # the Studio refuses the song otherwise
        entry = {"track_id": track_id, "title": row.get("title"), "artist": row.get("artist"), "start_s": start, "samples": []}
        excerpt = studio.sources.cut({"kind": "library", "track_id": track_id}, start_s=start, duration_s=15.0)
        audio.write_wav(song_dir / "original.wav", excerpt.samples)
        for j, maqam_id in enumerate(MAQAMAT):
            request = PerformanceRequest(persona=personas.get(PERSONA).persona, source={"kind": "library", "track_id": track_id},
                                         maqam_id=maqam_id, start_s=start, duration_s=15.0, provider="local-dsp", seed=k)
            performance_id = f"{k:02d}{j:02d}" + "0" * 28
            performance = run_performance(studio, request, performance_id)
            made = settings.performances_dir / performance_id / "audio.wav"
            shutil.copyfile(made, song_dir / f"{maqam_id}.wav")
            written = audio.load_vocal(made)
            # the engine on its own, on the same input the Studio gave it here, for the checks
            result = maqam.retune(excerpt.samples, audio.SR, maqam_id)
            moves, kept = path_kept(result.notes_before, result.notes_after)
            entry["samples"].append({
                "file": f"{track_id}/{maqam_id}.wav", "maqam": maqam_id, "tonic_hz": round(result.tonic_hz, 2),
                "source_mode": result.source_mode, "within_15_cents": result.within_15_cents, "notes": len(result.notes_before),
                "path_moves": moves, "path_moves_kept": kept,
                "peak_engine": round(float(np.max(np.abs(result.audio))), 3), "peak_written": round(float(np.max(np.abs(written))), 3),
                "warnings": list(performance.warnings),
            })
            print(f"{track_id} {maqam_id}: tonic {result.tonic_hz:.1f} Hz, path {kept}/{moves}, peak {np.max(np.abs(written)):.2f}", flush=True)
        report["songs"].append(entry)
    report["separated"] = not any("not separated" in w for song in report["songs"] for x in song["samples"] for w in x["warnings"])
    (OUT / "samples.json").write_text(json.dumps(report, indent=1, default=float) + "\n", encoding="utf-8")
    shutil.rmtree(data_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
