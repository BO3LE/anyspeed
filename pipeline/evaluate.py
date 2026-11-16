#!/usr/bin/env python3
"""Evaluation "the paper's way": top-1 hit rate by playback speed and clip length.

Protocol (PeakNetFP, ISMIR 2025, Sec. 4):
  * database  - the 500 FMA test clips (30 s each)
  * queries   - the same clips time-stretched with SoX ``tempo`` at 15 factors,
                0.5x ... 2x; excerpts of 2, 3, 5, 6 and 10 s
  * metric    - top-1 hit rate: is the best-scoring track the right one?
  * size      - 2,000 queries per (speed, length) cell: 4 excerpts per track

Both engines answer every query. For each query we also keep the score of the
best *wrong* track; those scores are what the decision thresholds are
calibrated on (Wang 2003, Sec. 2.3.1: pick the threshold from the score
distribution of incorrectly-matching tracks for a target false-positive rate).

Differences from the paper, stated plainly:
  * no 100k-track "dummy" database - our index holds only the 500 library
    tracks, so absolute numbers are easier than the paper's;
  * excerpts start at random positions (not on the 0.5 s segment grid) and
    always lie inside one track;
  * stretched audio comes from ``--stretch-dir`` (the paper's own files) when
    given, otherwise it is generated here with the same tool (SoX tempo).

    python pipeline/evaluate.py --data services/api/data --audio data/library/wav \
        --out services/api/data/eval.json --rows data/eval/rows.npz --workers 10
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import wave
from multiprocessing import Pool

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np

SPEEDS = [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.975, 1.0, 1.05, 1.1, 1.2, 1.4, 1.6, 1.8, 2.0]
LENGTHS = [2, 3, 5, 6, 10]
FS = 8000

_REC = None
_ARGS = None


def load_wav(path: str) -> np.ndarray:
    with wave.open(path, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (FS, 1, 2):
            raise RuntimeError(f"{path}: expected 8 kHz mono 16-bit PCM")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def sox_tempo(path: str, factor: float, sox: str) -> np.ndarray:
    """Time-stretch with SoX ``tempo`` (WSOLA; pitch unchanged), as in the paper."""
    out = subprocess.run(
        [sox, "-V1", path, "-t", "raw", "-e", "signed-integer", "-b", "16", "-c", "1", "-r", str(FS), "-", "tempo", f"{factor:g}"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(out, dtype=np.int16).astype(np.float32) / 32768.0


def stretched(track_id: str, factor: float) -> np.ndarray:
    a = _ARGS
    if a["stretch_dir"]:
        folder = f"tempo-{factor:.3f}".replace(".", "_")
        p = os.path.join(a["stretch_dir"], folder, track_id[:3], f"{track_id}.wav")
        if os.path.exists(p):
            return load_wav(p)
        if a["require_stretch_dir"]:
            raise RuntimeError(f"missing {p}")
    src = os.path.join(a["audio"], f"{track_id}.wav")
    return load_wav(src) if factor == 1.0 else sox_tempo(src, factor, a["sox"])


def _init(args: dict) -> None:
    global _REC, _ARGS
    from anyspeed.service import Recognizer

    _ARGS = args
    _REC = Recognizer(args["data"])


def _one_track(track_idx: int) -> np.ndarray:
    """All queries for one track. Rows: [track, speed_i, length_i, engine, hit, score, wrong_best, speed_est]."""
    from anyspeed.peaknet.frontend import peaks_from_audio

    rec, a = _REC, _ARGS
    track_id = rec.tracks[track_idx]["id"]
    rows = []
    longest = max(a["lengths"]) * FS
    for si, factor in enumerate(a["speeds"]):
        y = stretched(track_id, factor)
        rng = np.random.default_rng([a["seed"], track_idx, int(round(factor * 1000))])
        for _ in range(a["starts"]):
            span = min(longest, len(y))
            start = int(rng.integers(0, len(y) - span + 1))
            clip = y[start : start + span]
            emb = rec.model.embed(peaks_from_audio(clip))               # fingerprint the excerpt once
            for li, seconds in enumerate(a["lengths"]):
                n = seconds * FS
                if n > len(clip):
                    continue
                # --- PeakNetFP: first (2 * seconds - 1) segments = the first `seconds` of the excerpt
                r = rec.peaknet.match(emb[: 2 * seconds - 1], query_hop_s=0.5, top_k=5)
                cands = r["candidates"]
                top = cands[0][0] if cands else -1
                wrong = max([s for t, s in cands if t != track_idx], default=0.0)
                est = r["speed"] if r["speed"] is not None else np.nan
                rows.append([track_idx, si, li, 1, float(top == track_idx), r["score"], wrong, est])
                # --- Classic
                c = rec.classic.match(clip[:n], top_k=5)
                cands = c["candidates"]
                top = cands[0][0] if cands else -1
                wrong = max([s for t, s in cands if t != track_idx], default=0.0)
                rows.append([track_idx, si, li, 0, float(top == track_idx), float(c["score"]), float(wrong), np.nan])
    return np.asarray(rows, dtype=np.float64)


def summarise(rows: np.ndarray, speeds, lengths, thresholds: dict) -> dict:
    out = {}
    for engine, name in ((0, "classic"), (1, "peaknet")):
        e = rows[rows[:, 3] == engine]
        thr = thresholds[name]
        hit = np.full((len(lengths), len(speeds)), np.nan)
        found = np.full_like(hit, np.nan)         # right track AND above the decision threshold
        false_accept = np.full_like(hit, np.nan)  # wrong track accepted
        mae = np.full_like(hit, np.nan)
        within5 = np.full_like(hit, np.nan)
        counts = np.zeros_like(hit, dtype=int)
        for li in range(len(lengths)):
            for si in range(len(speeds)):
                m = (e[:, 1] == si) & (e[:, 2] == li)
                if not m.any():
                    continue
                cell = e[m]
                counts[li, si] = len(cell)
                hit[li, si] = cell[:, 4].mean()
                found[li, si] = np.mean((cell[:, 4] == 1) & (cell[:, 5] >= thr))
                false_accept[li, si] = np.mean((cell[:, 4] == 0) & (cell[:, 5] >= thr))
                if engine == 1:
                    ok = (cell[:, 4] == 1) & np.isfinite(cell[:, 7])
                    if ok.any():
                        err = np.abs(cell[ok, 7] - speeds[si])
                        mae[li, si] = err.mean()
                        within5[li, si] = np.mean(err <= 0.05 * speeds[si])

        def tolist(a, nd=4):
            return [[None if not np.isfinite(v) else round(float(v), nd) for v in row] for row in a]

        out[name] = {"hit_rate": tolist(hit), "found_rate": tolist(found), "false_accept_rate": tolist(false_accept), "threshold": thr}
        if engine == 1:
            out[name]["speed_mae"] = tolist(mae)
            out[name]["speed_within_5pct"] = tolist(within5)
        out[name]["queries"] = counts.tolist()
    return out


def calibrate(rows: np.ndarray, lengths, target_fpr: float) -> dict:
    """Threshold = score exceeded by the best wrong track in only ``target_fpr`` of queries.

    Calibrated on clips of 5 s and longer (what the app records), all speeds pooled.
    """
    long_enough = np.isin(rows[:, 2], [i for i, s in enumerate(lengths) if s >= 5])
    out = {}
    for engine, name in ((0, "classic"), (1, "peaknet")):
        wrong = rows[(rows[:, 3] == engine) & long_enough, 6]
        q = float(np.quantile(wrong, 1.0 - target_fpr)) if len(wrong) else 0.0
        out[name] = int(np.floor(q)) + 1 if engine == 0 else round(q + 0.005, 3)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="API data dir (indexes, tracks.json)")
    ap.add_argument("--audio", required=True, help="library wav folder")
    ap.add_argument("--stretch-dir", default=None, help="the paper's query_stretch folder (tempo-*/xxx/id.wav)")
    ap.add_argument("--require-stretch-dir", action="store_true", help="fail instead of falling back to local SoX")
    ap.add_argument("--out", required=True, help="eval.json for the API")
    ap.add_argument("--rows", default=None, help="save raw per-query rows (.npz)")
    ap.add_argument("--limit-tracks", type=int, default=0)
    ap.add_argument("--starts", type=int, default=4, help="excerpts per track and speed (4 x 500 = 2,000 per cell)")
    ap.add_argument("--speeds", default=None, help="comma-separated subset of speeds")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--seed", type=int, default=2025)
    ap.add_argument("--target-fpr", type=float, default=0.005)
    ap.add_argument("--no-calibrate", action="store_true", help="keep the thresholds already in index_meta.json")
    ap.add_argument("--sox", default=os.path.join(os.path.dirname(sys.executable), "sox"))
    args = ap.parse_args()

    speeds = [float(s) for s in args.speeds.split(",")] if args.speeds else SPEEDS
    with open(os.path.join(args.data, "tracks.json"), encoding="utf-8") as fh:
        n_tracks = len(json.load(fh))
    todo = list(range(n_tracks))
    if args.limit_tracks:
        todo = [int(i) for i in np.linspace(0, n_tracks - 1, args.limit_tracks).astype(int)]

    cfg = {"data": args.data, "audio": args.audio, "stretch_dir": args.stretch_dir, "require_stretch_dir": args.require_stretch_dir,
           "speeds": speeds, "lengths": LENGTHS, "starts": args.starts, "seed": args.seed, "sox": args.sox}
    t0 = time.time()
    chunks = []
    with Pool(args.workers, initializer=_init, initargs=(cfg,)) as pool:
        for k, r in enumerate(pool.imap_unordered(_one_track, todo), 1):
            chunks.append(r)
            if k % 25 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)} tracks  {time.time() - t0:.0f} s", flush=True)
    rows = np.concatenate(chunks, axis=0)
    elapsed = time.time() - t0

    meta_path = os.path.join(args.data, "index_meta.json")
    with open(meta_path) as fh:
        meta = json.load(fh)
    if args.no_calibrate:
        thresholds = {"classic": meta["thresholds"]["classic"], "peaknet": meta["thresholds"]["peaknet"]}
    else:
        thresholds = calibrate(rows, LENGTHS, args.target_fpr)
        meta["thresholds"] = {**thresholds, "calibrated": True, "target_false_positive_rate": args.target_fpr,
                              "method": "quantile of the best wrong-track score, clips >= 5 s, all speeds pooled"}
        with open(meta_path, "w") as fh:
            json.dump(meta, fh, indent=1)

    engines = summarise(rows, speeds, LENGTHS, thresholds)
    used_paper_files = bool(args.stretch_dir)
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dataset": {
            "name": "PeakNetFP time-stretched test set (Zenodo 10.5281/zenodo.15646861)",
            "tracks": len(todo),
            "queries_per_cell": len(todo) * args.starts,
            "stretch_tool": "SoX tempo",
            "stretched_audio": "the paper's published files" if used_paper_files else "generated locally with SoX tempo from the paper's unstretched clips",
            "database": f"{n_tracks} library tracks (no distractor tracks)",
        },
        "speeds": speeds,
        "lengths_s": LENGTHS,
        "engines": engines,
        "thresholds": thresholds,
        "paper": PAPER,
        "runtime_s": round(elapsed, 1),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump(result, fh, indent=1)
    if args.rows:
        os.makedirs(os.path.dirname(os.path.abspath(args.rows)), exist_ok=True)
        np.savez_compressed(args.rows, rows=rows, speeds=np.asarray(speeds), lengths=np.asarray(LENGTHS),
                            columns=np.asarray(["track", "speed_i", "length_i", "engine(0=classic,1=peaknet)", "hit", "score", "wrong_best", "speed_est"]))

    # console table
    print(f"\n{len(rows):,} engine answers in {elapsed:.0f} s   thresholds: {thresholds}")
    for name in ("classic", "peaknet"):
        print(f"\nTop-1 hit rate (%) - {name}")
        print("  len\\speed " + " ".join(f"{s:>6g}" for s in speeds))
        for li, seconds in enumerate(LENGTHS):
            print(f"  {seconds:>4d} s    " + " ".join("     -" if v is None else f"{100 * v:6.1f}" for v in engines[name]["hit_rate"][li]))
    print("\nPeakNetFP speed estimate, mean abs error (x)")
    for li, seconds in enumerate(LENGTHS):
        print(f"  {seconds:>4d} s    " + " ".join("     -" if v is None else f"{v:6.3f}" for v in engines["peaknet"]["speed_mae"][li]))
    print(f"\nwrote {args.out}")
    return 0


# What the paper itself reports (text of Sec. 5; its per-cell values are only plotted in Fig. 4).
PAPER = {
    "reference": "Cortes-Sebastia et al., PeakNetFP, ISMIR 2025 (arXiv:2506.21086)",
    "note": "The paper searches the 500 test tracks hidden among 100,000 distractor tracks; our index holds the 500 tracks only, so our numbers are not directly comparable and should be higher.",
    "claims": [],
}


if __name__ == "__main__":
    sys.exit(main())
