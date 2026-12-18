#!/usr/bin/env python3
"""Speed x pitch evaluation: how often each engine names the right song when the query is
time-stretched AND pitch-shifted. Writes the 2-D matrix the /evaluation page draws.

Protocol (extends pipeline/evaluate.py, which is the paper's speed-only test):
  * database  - the library tracks (30 s each), both engines, exactly as the API runs them
  * queries   - every library track, time-stretched by ``speed`` (SoX ``tempo``, the paper's tool),
                THEN pitch-shifted by ``pitch_st`` semitones (``librosa.effects.pitch_shift``, or
                SoX ``pitch`` if librosa is not installed), then cut into excerpts of each clip length
  * grid      - speeds x pitches x clip lengths; the defaults are the spec's grid
  * metrics   - per engine: top-1 hit rate (right track ranked first, whatever its score: the paper's
                metric); PeakNetFP only: speed MAE, pitch MAE, mean estimated speed / pitch (over the
                correct answers), mean latency
  * resampled - a cell is flagged ``is_resampled`` when pitch_st == round(12 * log2(speed)): what a
                record or tape does ("Nightcore / Slowed+Reverb")

A cell needs a stretched track at least as long as the excerpt. The library clips are 30 s, so a 20 s
excerpt does not exist at 2x (15 s); such cells have no queries and are left out of the file (the page
shows "-"). Nothing here is estimated or filled in: every number in the output is measured.

Needs ``pitch_profiles.npz`` in --data (pipeline/build_pitch_profiles.py) for the pitch estimate; pass
--no-pitch to evaluate hit rates and speed only.

    python pipeline/eval_speed_pitch.py --data services/api/data --audio data/library/wav \
        --out apps/web/public/data/evaluation_matrix.json --workers 10

Quick look (a few tracks, a few cells):
    python pipeline/eval_speed_pitch.py --data services/api/data --audio data/library/wav \
        --out /tmp/matrix.json --limit-tracks 20 --speeds 1,1.4 --pitches 0,2 --lengths 5,10 --starts 1
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from multiprocessing import Pool

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np

from evaluate import load_wav, sox_tempo

FS = 8000
SPEEDS = [0.5, 0.7, 0.9, 1.0, 1.1, 1.4, 2.0]
PITCHES = [-6, -4, -3, -2, -1, 0, 1, 2, 3, 4, 6]
LENGTHS = [3, 5, 10, 15, 20]

_REC = None
_ARGS: dict = {}


def resample_pitch(speed: float) -> int:
    """round(12 * log2(speed)), rounding halves up like JavaScript's Math.round (matches the web app)."""
    return math.floor(12.0 * math.log2(speed) + 0.5)


def is_resampled(speed: float, pitch_st: int) -> bool:
    return pitch_st == resample_pitch(speed)


# ---- query rendering -------------------------------------------------------------------------

def stretch(path: str, speed: float, tool: str, sox: str) -> np.ndarray:
    if speed == 1.0:
        return load_wav(path)
    if tool == "sox":
        return sox_tempo(path, speed, sox)
    import librosa

    return librosa.effects.time_stretch(load_wav(path), rate=speed).astype(np.float32)


def pitch_shift(x: np.ndarray, st: int, tool: str, sox: str) -> np.ndarray:
    if st == 0:
        return x
    if tool == "librosa":
        import librosa

        return librosa.effects.pitch_shift(x, sr=FS, n_steps=float(st)).astype(np.float32)
    raw = (np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()
    out = subprocess.run(
        [sox, "-V1", "-t", "raw", "-e", "signed-integer", "-b", "16", "-c", "1", "-r", str(FS), "-",
         "-t", "raw", "-e", "signed-integer", "-b", "16", "-c", "1", "-r", str(FS), "-", "pitch", str(st * 100)],
        input=raw, check=True, capture_output=True,
    ).stdout
    return np.frombuffer(out, dtype=np.int16).astype(np.float32) / 32768.0


# ---- one track -> one row per query ------------------------------------------------------------

# columns of the rows this module produces
COLUMNS = ["speed_i", "pitch_i", "length_i", "classic_hit", "classic_ms", "peaknet_hit", "peaknet_ms", "speed_est", "pitch_est"]


def _init(args: dict) -> None:
    global _REC, _ARGS
    from anyspeed.service import Recognizer

    _ARGS = args
    _REC = Recognizer(args["data"])
    if _REC.pitch is None and not args["no_pitch"]:
        raise SystemExit("pitch_profiles.npz is missing in --data: run pipeline/build_pitch_profiles.py (or pass --no-pitch)")


def _one_track(track_idx: int) -> np.ndarray:
    a = _ARGS
    track = _REC.tracks[track_idx]
    path = os.path.join(a["audio"], f"{track['id']}.wav")
    rng = np.random.default_rng(a["seed"] * 100003 + track_idx)     # same queries on every run
    rows = []
    for si, speed in enumerate(a["speeds"]):
        stretched = stretch(path, speed, a["stretch_tool"], a["sox"])
        # excerpt starts are drawn once per (track, speed, length) and reused for every pitch, so cells of one
        # column differ only by the pitch shift
        starts = {}
        for li, length in enumerate(a["lengths"]):
            n = int(length * FS)
            starts[li] = rng.integers(0, len(stretched) - n + 1, size=a["starts"]) if len(stretched) >= n else None
        for pi, pitch in enumerate(a["pitches"]):
            if all(v is None for v in starts.values()):
                continue
            shifted = pitch_shift(stretched, pitch, a["pitch_tool"], a["sox"])
            for li, length in enumerate(a["lengths"]):
                if starts[li] is None:
                    continue
                n = int(length * FS)
                for st in starts[li]:
                    clip = shifted[int(st): int(st) + n]
                    if len(clip) < n:
                        continue
                    res = _REC.identify_samples(clip, debug=False)
                    c, p = res["engines"]["classic"], res["engines"]["peaknet"]
                    rows.append([
                        si, pi, li,
                        float(c["track"] is not None and c["track"]["id"] == track["id"]), c["latency_ms"],
                        float(p["track"] is not None and p["track"]["id"] == track["id"]), p["latency_ms"],
                        np.nan if p["speed"] is None else p["speed"],
                        np.nan if p["pitch_st"] is None else p["pitch_st"],
                    ])
    return np.array(rows, dtype=np.float64).reshape(-1, len(COLUMNS))


# ---- aggregation ----------------------------------------------------------------------------

def aggregate(rows: np.ndarray, args: dict, n_tracks: int) -> dict:
    cells = []
    for si, speed in enumerate(args["speeds"]):
        for pi, pitch in enumerate(args["pitches"]):
            for li, length in enumerate(args["lengths"]):
                r = rows[(rows[:, 0] == si) & (rows[:, 1] == pi) & (rows[:, 2] == li)]
                if len(r) == 0:
                    continue
                ok = r[:, 5] == 1.0                                       # PeakNetFP right
                sp = r[ok & ~np.isnan(r[:, 7]), 7]
                pt = r[ok & ~np.isnan(r[:, 8]), 8]
                peak = {"top1_hit_rate": round(float(r[:, 5].mean()), 4), "mean_latency_ms": round(float(r[:, 6].mean()), 1)}
                if len(sp):
                    peak["speed_mae"] = round(float(np.abs(sp - speed).mean()), 4)
                    peak["speed_est_mean"] = round(float(sp.mean()), 3)
                if len(pt):
                    peak["pitch_mae_st"] = round(float(np.abs(pt - pitch).mean()), 3)
                    peak["pitch_est_mean_st"] = round(float(pt.mean()), 2)
                cells.append({
                    "speed": speed, "pitch_st": pitch, "clip_len_s": length,
                    "is_resampled": is_resampled(speed, pitch),
                    "queries": int(len(r)),
                    "classic": {"top1_hit_rate": round(float(r[:, 3].mean()), 4), "mean_latency_ms": round(float(r[:, 4].mean()), 1)},
                    "peaknetfp": peak,
                })
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset": {
            "name": f"AnySpeed library, {n_tracks} tracks, time-stretched then pitch-shifted",
            "tracks": n_tracks,
            "queries_per_cell": args["starts"] * n_tracks,
            "stretch_tool": "SoX tempo" if args["stretch_tool"] == "sox" else "librosa time_stretch",
            "pitch_tool": "librosa pitch_shift" if args["pitch_tool"] == "librosa" else "SoX pitch",
            "note": "Top-1 hit rate; excerpts longer than the stretched 30 s track are left out. No distractor tracks.",
        },
        "clip_lengths": args["lengths"],
        "speeds": args["speeds"],
        "pitch_semitones": args["pitches"],
        "cells": cells,
    }


def _floats(text: str) -> list[float]:
    return [float(v) for v in text.split(",") if v.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="API data dir (indexes, tracks.json, pitch_profiles.npz)")
    ap.add_argument("--audio", required=True, help="library wav folder (8 kHz mono 16-bit)")
    ap.add_argument("--out", required=True, help="evaluation_matrix.json (apps/web/public/data/)")
    ap.add_argument("--speeds", default=",".join(f"{s:g}" for s in SPEEDS))
    ap.add_argument("--pitches", default=",".join(str(p) for p in PITCHES))
    ap.add_argument("--lengths", default=",".join(str(n) for n in LENGTHS))
    ap.add_argument("--starts", type=int, default=2, help="excerpts per track and cell")
    ap.add_argument("--limit-tracks", type=int, default=0)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--seed", type=int, default=2025)
    ap.add_argument("--stretch-tool", choices=["sox", "librosa"], default="sox", help="sox = the paper's tool")
    ap.add_argument("--pitch-tool", choices=["librosa", "sox"], default=None, help="default: librosa if installed, else sox")
    ap.add_argument("--no-pitch", action="store_true", help="skip the pitch estimate (hit rates and speed only)")
    ap.add_argument("--sox", default=os.path.join(os.path.dirname(sys.executable), "sox"))
    cli = ap.parse_args()

    pitch_tool = cli.pitch_tool
    if pitch_tool is None:
        try:
            import librosa  # noqa: F401

            pitch_tool = "librosa"
        except ImportError:
            pitch_tool = "sox"
    args = {
        "data": cli.data, "audio": cli.audio, "seed": cli.seed, "starts": cli.starts, "sox": cli.sox,
        "stretch_tool": cli.stretch_tool, "pitch_tool": pitch_tool, "no_pitch": cli.no_pitch,
        "speeds": _floats(cli.speeds), "pitches": [int(v) for v in _floats(cli.pitches)], "lengths": [int(v) for v in _floats(cli.lengths)],
    }

    with open(os.path.join(cli.data, "tracks.json"), encoding="utf-8") as fh:
        n_total = len(json.load(fh))
    n_tracks = min(n_total, cli.limit_tracks) if cli.limit_tracks else n_total
    n_cells = len(args["speeds"]) * len(args["pitches"]) * len(args["lengths"])
    print(f"{n_tracks} tracks x {n_cells} cells x {cli.starts} excerpts, stretch={args['stretch_tool']}, pitch={pitch_tool}, workers={cli.workers}", flush=True)

    t0 = time.time()
    parts = []
    with Pool(cli.workers, initializer=_init, initargs=(args,)) as pool:
        for n, part in enumerate(pool.imap(_one_track, range(n_tracks)), 1):
            parts.append(part)
            if n % 10 == 0 or n == n_tracks:
                print(f"  {n}/{n_tracks} tracks  ({time.time() - t0:.0f} s)", flush=True)
    rows = np.concatenate(parts) if parts else np.zeros((0, len(COLUMNS)))
    out = aggregate(rows, args, n_tracks)
    os.makedirs(os.path.dirname(os.path.abspath(cli.out)), exist_ok=True)
    with open(cli.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"wrote {cli.out}: {len(out['cells'])} cells, {len(rows)} queries, {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
