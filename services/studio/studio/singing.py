"""Where the singing is in each library preview.

    python -m studio.singing            measure the songs that are not in the table yet
    python -m studio.singing --again    measure every song

A library of 500 songs has many instrumentals, and a persona has nothing to sing in those. This
separates each preview a persona may sing once, finds the 15 seconds that hold the most singing,
and writes ``singing.json`` beside this file. ``GET /v1/tracks`` hands that to the page, which then
lists the songs with singing first and opens each at its best part.

Everything runs on this machine and only numbers are written: no audio is kept. It takes a few
seconds a song and can be stopped and started again.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from . import audio
from .config import Settings

TABLE = Path(__file__).with_name("singing.json")
WINDOW_S = 15.0
FRAME_S = 0.5
# A half second counts as sung when the vocal stem is audible and is not just what leaks into it.
AUDIBLE_DBFS = -45.0
LEAK_RATIO = 0.05


def best_window(vocals: np.ndarray, mix: np.ndarray, sample_rate: int = audio.SR) -> dict:
    """``{"start_s", "sung", "share"}`` of the window with the most singing.

    ``sung`` is the part of the window's time that is sung and ``share`` the part of its energy that
    is in the vocal stem, both 0..1. A recording shorter than the window is one window.
    """
    size = max(1, int(FRAME_S * sample_rate))
    count = min(len(vocals), len(mix)) // size
    if count == 0:
        return {"start_s": 0.0, "sung": 0.0, "share": 0.0}
    def energy(x: np.ndarray) -> np.ndarray:
        return np.sum(np.asarray(x[: count * size], dtype=np.float64).reshape(count, size) ** 2, axis=1)
    voice, whole = energy(vocals), energy(mix)
    sung = (voice / size >= 10 ** (AUDIBLE_DBFS / 10)) & (voice >= LEAK_RATIO * whole)
    width = min(count, int(round(WINDOW_S / FRAME_S)))
    best = max(range(count - width + 1),
               key=lambda i: (int(np.sum(sung[i: i + width])), float(np.sum(voice[i: i + width])), -i))
    total = float(np.sum(whole[best: best + width]))
    return {"start_s": round(best * FRAME_S, 1), "sung": round(float(np.mean(sung[best: best + width])), 3),
            "share": round(min(1.0, float(np.sum(voice[best: best + width])) / total), 3) if total > 0 else 0.0}


def read_table(path: Path = TABLE) -> dict[str, dict]:
    """The measured songs by id; empty when the table is missing or unreadable, which only hides the hint."""
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8"))["tracks"]
        return {str(k): v for k, v in rows.items() if isinstance(v, dict) and {"start_s", "sung", "share"} <= v.keys()}
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return {}


def write_table(rows: dict[str, dict], path: Path = TABLE) -> None:
    head = {"made_by": "python -m studio.singing", "window_s": WINDOW_S, "audible_dbfs": AUDIBLE_DBFS, "leak_ratio": LEAK_RATIO}
    lines = ",\n".join(f"  {json.dumps(k)}: {json.dumps(rows[k])}" for k in sorted(rows))
    text = json.dumps(head)[:-1] + ', "tracks": {\n' + lines + "\n}}\n"
    temporary = Path(path).with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    import dataclasses

    from .separate import SeparationError, build_separator
    from .sources import Library

    again = "--again" in (sys.argv[1:] if argv is None else argv)
    settings = Settings.load()
    library = Library(settings.tracks_json, settings.library_audio_dir, settings.extra_allowed_licenses)
    tracks, _ = library.listing()
    rows = {} if again else read_table()
    todo = [t for t in tracks if t["id"] not in rows]
    print(f"{len(tracks)} songs a persona may sing, {len(todo)} to measure", flush=True)
    began = time.time()
    with tempfile.TemporaryDirectory(prefix="anyspeed-singing-") as scratch:       # the stems are not worth keeping
        separator = build_separator(dataclasses.replace(settings, data_dir=Path(scratch)))
        reason = separator.unavailable_reason()
        if reason or not separator.separates:
            print(f"The songs cannot be separated here: {reason or 'separation is not set up'}", file=sys.stderr)
            return 1
        for number, track in enumerate(todo, 1):
            try:
                mix = audio.load_vocal(library.preview_path(track["id"]))
                rows[track["id"]] = found = best_window(separator.separate(mix, audio.SR)["vocals"], mix)
            except (SeparationError, OSError, ValueError) as exc:
                print(f"{track['id']}  skipped: {exc}", flush=True)
                continue
            write_table(rows)
            print(f"{number:3}/{len(todo)} {track['id']} from {found['start_s']:4.1f} s, sung {found['sung']:.0%}, share {found['share']:.0%}  {track['title'][:40]}", flush=True)
    print(f"done in {time.time() - began:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
