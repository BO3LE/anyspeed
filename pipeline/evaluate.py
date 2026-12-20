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

AnySpeed's pitch search (``anyspeed/pitch_search.py``, not part of the paper) is
calibrated here too. For every PeakNetFP query the search is also run with the
query's own track removed from the database; the lead its best pass reaches
there sets the margin a searched result must clear. ``hit_rate`` stays the plain
network's top-1 rate, the paper's metric; ``found_rate``, ``false_accept_rate``
and ``unknown_song_accept_rate`` describe what the app reports, search included.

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
    from anyspeed.pitch_search import PitchSearchConfig
    from anyspeed.service import Recognizer

    _ARGS = args
    _REC = Recognizer(args["data"])
    if _REC.search is None:                    # not calibrated yet: that is what this run is for
        _REC.search = PitchSearchConfig()


# "unknown_*": the same query with its own track removed from the database = a song that is not in the library
COLUMNS = ["track", "speed_i", "length_i", "engine(0=classic,1=peaknet)", "hit", "score", "unknown_best", "speed_est", "second", "unknown_second",
           # pitch search, PeakNetFP rows only (NaN where it was not run): its best pass other than the plain one -
           # did it rank the right track first, its lead over its own threshold, and that lead for an unknown song
           "search_hit", "search_lead", "unknown_search_lead"]
S_HIT, S_LEAD, US_LEAD = 10, 11, 12
# For the song's own track the search only runs when the plain pass does not clearly find it
# (pitch_search.CLEAR_LEAD), which is rare. Those passes are skipped unless the plain score is within
# this distance of that point: room for the thresholds to move when they are recalibrated below.
KNOWN_SLACK = 0.05


def _scores(cands, track_idx):
    """(top track, top score, runner-up score, best wrong score, second-best wrong score)."""
    top = cands[0][0] if cands else -1
    score = float(cands[0][1]) if cands else 0.0
    second = float(cands[1][1]) if len(cands) > 1 else 0.0
    wrong = [float(v) for t, v in cands if t != track_idx]
    return top, score, second, (wrong[0] if wrong else 0.0), (wrong[1] if len(wrong) > 1 else 0.0)


def _one_track(track_idx: int) -> np.ndarray:
    """All queries for one track; one row per (query, engine) with the columns in COLUMNS."""
    from anyspeed.peaknet.frontend import SEGMENT, SEGMENT_HOP, peaks_from_audio
    from anyspeed.pitch_search import hypothesis_length, undo_shift

    rec, a = _REC, _ARGS
    track_id = rec.tracks[track_idx]["id"]
    rows = []
    longest = max(a["lengths"]) * FS
    for si, factor in enumerate(a["speeds"]):
        y = stretched(track_id, factor)
        rng = np.random.default_rng([a["seed"], track_idx, int(round(factor * 1000))])
        for excerpt in range(a["starts"]):
            span = min(longest, len(y))
            start = int(rng.integers(0, len(y) - span + 1))
            clip = y[start : start + span]
            emb = rec.model.embed(peaks_from_audio(clip))               # fingerprint the excerpt once
            hyp_emb = {}                                                 # ... and once per pitch hypothesis, when one is needed

            def hypothesis(st: float, n: int) -> np.ndarray:
                """Fingerprints of the first ``n`` samples of the excerpt after undoing a shift of ``st`` semitones."""
                if st not in hyp_emb:
                    hyp_emb[st] = rec.model.embed(peaks_from_audio(undo_shift(clip, st)))
                return hyp_emb[st][: max(1, (hypothesis_length(n, st) - SEGMENT) // SEGMENT_HOP + 1)]

            for li, seconds in enumerate(a["lengths"]):
                n = seconds * FS
                if n > len(clip):
                    continue
                x = clip[:n]
                # --- PeakNetFP: first (2 * seconds - 1) segments = the first `seconds` of the excerpt
                q = emb[: 2 * seconds - 1]
                plain = rec.peaknet_pass(x, emb=q)
                r = plain.r
                top, score, second, _, _ = _scores(r["candidates"], track_idx)
                est = r["speed"] if r["speed"] is not None else np.nan
                plain_unknown = rec.peaknet_pass(x, emb=q, exclude=track_idx)
                u = plain_unknown.r["candidates"]
                unknown = float(u[0][1]) if u else 0.0
                unknown2 = float(u[1][1]) if len(u) > 1 else 0.0
                # --- pitch search: the app's own routine, fed the hypothesis fingerprints cut from this excerpt
                search_hit = search_lead = unknown_search_lead = np.nan
                if a["search"] and seconds >= rec.search.min_seconds:
                    def best_pass(first, exclude):
                        make = lambda st: rec.peaknet_pass(x, st, emb=hypothesis(st, n), exclude=exclude)
                        return rec.peaknet_search(x, first, make_pass=make, exclude=exclude)[0]

                    if a["search_all"] or plain.lead < rec.search.clear_lead + KNOWN_SLACK:
                        b = best_pass(plain, None)
                        search_hit, search_lead = float(b.top == track_idx), max(b.lead, -9.0)
                    if excerpt < a["search_starts"]:           # the costly side: always runs, so only for some excerpts
                        unknown_search_lead = max(best_pass(plain_unknown, track_idx).lead, -9.0)
                rows.append([track_idx, si, li, 1, float(top == track_idx), score, unknown, est, second, unknown2, search_hit, search_lead, unknown_search_lead])
                # --- Classic
                c = rec.classic.match(x, top_k=5)
                top, score, second, wrong, wrong2 = _scores(c["candidates"], track_idx)
                rows.append([track_idx, si, li, 0, float(top == track_idx), score, wrong, np.nan, second, wrong2, np.nan, np.nan, np.nan])
    return np.asarray(rows, dtype=np.float64)


def lead_over_threshold(engine: int, length_i: np.ndarray, score: np.ndarray, runner_up: np.ndarray, th: dict) -> np.ndarray:
    """Score minus the score needed to be reported as found (same logic as anyspeed.service.DecisionTable)."""
    table = th["by_length"]
    li = length_i.astype(int)
    col = lambda key: np.array([row[key] for row in table], dtype=np.float64)[li]
    if engine == 0:
        return score - col("classic")
    return score - np.minimum(col("peaknet"), np.maximum(col("peaknet_floor"), runner_up + col("peaknet_margin")))


def decide(engine: int, length_i: np.ndarray, score: np.ndarray, runner_up: np.ndarray, th: dict) -> np.ndarray:
    """The app's found / not-found rule, vectorised."""
    return lead_over_threshold(engine, length_i, score, runner_up, th) >= 0


def has_search(rows: np.ndarray) -> bool:
    return rows.shape[1] > US_LEAD and bool(np.isfinite(rows[:, US_LEAD]).any())


def with_search(p: np.ndarray, lengths, th: dict) -> dict:
    """Per PeakNetFP row: what the app reports once the pitch search is on (same rule as Recognizer._run_peaknet)."""
    ps = th["pitch_search"]
    li = p[:, 2].astype(int)
    margin = np.array([row["search_margin"] for row in th["by_length"]], dtype=np.float64)[li]
    eligible = np.asarray(lengths, dtype=np.float64)[li] >= ps["min_seconds"]

    plain_lead = lead_over_threshold(1, p[:, 2], p[:, 5], p[:, 8], th)
    plain, plain_right = plain_lead >= 0, p[:, 4] == 1
    plain_unknown = decide(1, p[:, 2], p[:, 6], p[:, 9], th)
    runs = eligible & (plain_lead < ps["clear_lead"])            # the search runs unless the plain pass clearly found a song
    if np.isnan(p[runs, S_LEAD]).any():
        raise SystemExit(f"{int(np.isnan(p[runs, S_LEAD]).sum())} queries need pitch-search results that were skipped: rerun with --search-all")
    search_lead = np.nan_to_num(p[:, S_LEAD], nan=-np.inf) - margin  # anything but the plain pass must clear the margin as well
    switched = runs & (search_lead > plain_lead)                 # ... and replaces the plain result only when it is further ahead
    accepted = np.where(switched, search_lead >= 0, plain)
    right = np.where(switched, p[:, S_HIT] == 1, plain_right)
    # An unknown song the plain pass accepted is already counted; the search can only add to those it turned
    # down. That side is measured on part of the queries (--search-starts): NaN where it was not.
    measured = np.isfinite(p[:, US_LEAD]) | ~eligible
    extra_unknown = np.where(measured, eligible & ~plain_unknown & (np.nan_to_num(p[:, US_LEAD], nan=-np.inf) >= margin), np.nan)
    return {
        "found": accepted & right, "false_accept": accepted & ~right,
        "searched": runs, "extra_unknown": extra_unknown, "unknown_measured": measured & eligible,
        "plain_found": plain & plain_right, "plain_false_accept": plain & ~plain_right, "plain_unknown": plain_unknown,
    }


def summarise(rows: np.ndarray, speeds, lengths, th: dict) -> dict:
    out = {}
    searching = "pitch_search" in th and has_search(rows)
    for engine, name in ((0, "classic"), (1, "peaknet")):
        e = rows[rows[:, 3] == engine]
        shape = (len(lengths), len(speeds))
        accepted = decide(engine, e[:, 2], e[:, 5], e[:, 8], th)        # what the app would report
        per_row = {
            "found": (e[:, 4] == 1) & accepted,
            "false_accept": (e[:, 4] == 0) & accepted,
            "unknown": decide(engine, e[:, 2], e[:, 6], e[:, 9], th),   # ... if the song were not in the library
        }
        if engine == 1 and searching:
            per_row = with_search(e, lengths, th)
        cells = {k: np.full(shape, np.nan) for k in ("hit", "unknown", *per_row)}
        mae, within5 = np.full(shape, np.nan), np.full(shape, np.nan)
        counts = np.zeros(shape, dtype=int)
        for li in range(len(lengths)):
            for si in range(len(speeds)):
                m = (e[:, 1] == si) & (e[:, 2] == li)
                if not m.any():
                    continue
                cell = e[m]
                counts[li, si] = len(cell)
                cells["hit"][li, si] = cell[:, 4].mean()
                for k, v in per_row.items():
                    cells[k][li, si] = np.nanmean(v[m]) if np.isfinite(v[m].astype(np.float64)).any() else np.nan
                if "plain_unknown" in per_row:                 # with the search: what the plain pass accepts + what only the search adds
                    cells["unknown"][li, si] = cells["plain_unknown"][li, si] + np.nan_to_num(cells["extra_unknown"][li, si])
                if engine == 1:
                    ok = (cell[:, 4] == 1) & np.isfinite(cell[:, 7])
                    if ok.any():
                        err = np.abs(cell[ok, 7] - speeds[si])
                        mae[li, si] = err.mean()
                        within5[li, si] = np.mean(err <= 0.05 * speeds[si])

        def tolist(a, nd=4):
            return [[None if not np.isfinite(v) else round(float(v), nd) for v in row] for row in a]

        longest = th["by_length"][-1]
        out[name] = {
            "hit_rate": tolist(cells["hit"]),
            "found_rate": tolist(cells["found"]),
            "false_accept_rate": tolist(cells["false_accept"]),
            "unknown_song_accept_rate": tolist(cells["unknown"]),
            "threshold": longest[name],                                   # at the longest clip length
            "threshold_by_length": [row[name] for row in th["by_length"]],
            "queries": counts.tolist(),
        }
        if engine == 1:
            out[name]["speed_mae"] = tolist(mae)
            out[name]["speed_within_5pct"] = tolist(within5)
            out[name]["margin_by_length"] = [row["peaknet_margin"] for row in th["by_length"]]
            out[name]["floor_by_length"] = [row["peaknet_floor"] for row in th["by_length"]]
            if searching:
                ps = th["pitch_search"]
                out[name]["pitch_search"] = {
                    "hypotheses_st": ps["hypotheses_st"], "min_seconds": ps["min_seconds"],
                    "target_false_positive_rate": ps["target_false_positive_rate"],
                    "margin_by_length": [row["search_margin"] if lengths[i] >= ps["min_seconds"] else None for i, row in enumerate(th["by_length"])],
                    "clear_lead": ps["clear_lead"],
                    "searched_rate": tolist(cells["searched"]),                     # share of queries the search ran for
                    # the three rates above without the search (the plain network and its decision rule) ...
                    "plain_found_rate": tolist(cells["plain_found"]),
                    "plain_false_accept_rate": tolist(cells["plain_false_accept"]),
                    "plain_unknown_song_accept_rate": tolist(cells["plain_unknown"]),
                    # ... and the unknown songs that only the search reports as found
                    "extra_unknown_song_accept_rate": tolist(cells["extra_unknown"]),
                    "unknown_queries": [[int(per_row["unknown_measured"][(e[:, 1] == si) & (e[:, 2] == li)].sum()) for si in range(len(speeds))]
                                        for li in range(len(lengths))],     # how many queries that last rate is measured on
                }
    return out


def calibrate(rows: np.ndarray, lengths, target_fpr: float) -> dict:
    """Decision thresholds from the scores an engine gives to *unknown* songs (Wang 2003, Sec. 2.3.1).

    For every query the engine is asked again with the query's own track removed
    from the database: that is how it scores a song that is not in the library.
    ``target_fpr`` is the share of such unknown songs we accept being reported as
    found - a design parameter, as in the paper. Thresholds are set separately
    for each clip length, all speeds pooled, because short clips give wrong
    tracks more room to score well by chance.

    * Classic  - the aligned-hash count that the best wrong track exceeds in
      only ``target_fpr`` of queries.
    * PeakNetFP - two ways to be accepted, each calibrated to ``target_fpr`` (so
      at most twice that together): an absolute score, or a lead over the
      runner-up track together with a floor at the median unknown-song score.
      The lead rule matters for degraded audio - a microphone in a room lowers
      every similarity, but the right track still stands clear of the rest.
    """
    q = 1.0 - target_fpr
    table = []
    for li, seconds in enumerate(lengths):
        c = rows[(rows[:, 3] == 0) & (rows[:, 2] == li)]
        p = rows[(rows[:, 3] == 1) & (rows[:, 2] == li)]
        table.append({
            "seconds": float(seconds),
            "classic": int(np.floor(np.quantile(c[:, 6], q))) + 1,
            "peaknet": round(float(np.quantile(p[:, 6], q)) + 0.005, 3),
            "peaknet_margin": round(float(np.quantile(p[:, 6] - p[:, 9], q)) + 0.005, 3),
            "peaknet_floor": round(float(np.median(p[:, 6])), 3),
        })
    return {"by_length": table}


def calibrate_search(rows: np.ndarray, lengths, th: dict, min_seconds: float, target_fpr: float) -> list[float]:
    """The extra score a searched result must have over its own threshold, per clip length.

    More passes are more chances for a song that is not in the library to score well by accident.
    The margin is set so that, among unknown songs the plain pass has already turned down, only
    ``target_fpr`` are reported as found by the search. Lengths below ``min_seconds`` are never
    searched; they carry the nearest calibrated value so the table stays a plain interpolation.
    """
    p = rows[rows[:, 3] == 1]
    p = p[np.isfinite(p[:, US_LEAD])]                              # the queries this side of the search was run for
    plain_unknown = decide(1, p[:, 2], p[:, 6], p[:, 9], th)
    best = np.where(plain_unknown, -np.inf, p[:, US_LEAD])        # already accepted: the search adds nothing there
    margins = []
    for li, seconds in enumerate(lengths):
        m = p[:, 2] == li
        margins.append(round(max(0.0, float(np.quantile(best[m], 1.0 - target_fpr))) + 0.005, 3) if seconds >= min_seconds else None)
    first = next(v for v in margins if v is not None)
    return [first if v is None else v for v in margins]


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
    ap.add_argument("--target-fpr", type=float, default=0.01, help="accepted share of unknown songs reported as found")
    ap.add_argument("--no-calibrate", action="store_true", help="keep the thresholds already in index_meta.json")
    ap.add_argument("--sox", default=os.path.join(os.path.dirname(sys.executable), "sox"))
    ap.add_argument("--from-rows", default=None, help="skip the queries: recompute thresholds and summary from a saved rows file")
    ap.add_argument("--no-pitch-search", action="store_true", help="skip the pitch-search passes (the search is then left uncalibrated, i.e. off)")
    ap.add_argument("--search-target-fpr", type=float, default=0.002, help="further share of unknown songs the pitch search may report as found")
    ap.add_argument("--search-all", action="store_true", help="run the pitch search for every query, not only where the plain pass is not clearly found")
    ap.add_argument("--search-starts", type=int, default=2,
                    help="of the excerpts per track and speed, how many also get the unknown-song side of the pitch search (it always runs, so it is the costly part)")
    args = ap.parse_args()

    from anyspeed import pitch_search

    speeds = [float(s) for s in args.speeds.split(",")] if args.speeds else SPEEDS
    with open(os.path.join(args.data, "tracks.json"), encoding="utf-8") as fh:
        n_tracks = len(json.load(fh))
    todo = list(range(n_tracks))
    if args.limit_tracks:
        todo = [int(i) for i in np.linspace(0, n_tracks - 1, args.limit_tracks).astype(int)]

    cfg = {"data": args.data, "audio": args.audio, "stretch_dir": args.stretch_dir, "require_stretch_dir": args.require_stretch_dir,
           "speeds": speeds, "lengths": LENGTHS, "starts": args.starts, "seed": args.seed, "sox": args.sox,
           "search": not args.no_pitch_search, "search_all": args.search_all, "search_starts": args.search_starts}
    t0 = time.time()
    if args.from_rows:
        with np.load(args.from_rows) as z:
            rows = z["rows"]
            speeds = [float(v) for v in z["speeds"]]
            saved = {k: z[k].item() for k in ("runtime_s", "tracks", "starts", "used_paper_files") if k in z.files}
        elapsed = float(saved.get("runtime_s", 0.0))
        n_eval_tracks = int(saved.get("tracks", len(np.unique(rows[:, 0]))))
        starts = int(saved.get("starts", args.starts))
        used_paper_files = bool(saved.get("used_paper_files", bool(args.stretch_dir)))
    else:
        chunks = []
        with Pool(args.workers, initializer=_init, initargs=(cfg,)) as pool:
            for k, r in enumerate(pool.imap_unordered(_one_track, todo), 1):
                chunks.append(r)
                if k % 25 == 0 or k == len(todo):
                    print(f"  {k}/{len(todo)} tracks  {time.time() - t0:.0f} s", flush=True)
        rows = np.concatenate(chunks, axis=0)
        elapsed = time.time() - t0
        n_eval_tracks, starts, used_paper_files = len(todo), args.starts, bool(args.stretch_dir)
        if args.rows:
            os.makedirs(os.path.dirname(os.path.abspath(args.rows)), exist_ok=True)
            np.savez_compressed(args.rows, rows=rows, speeds=np.asarray(speeds), lengths=np.asarray(LENGTHS), columns=np.asarray(COLUMNS),
                                runtime_s=elapsed, tracks=n_eval_tracks, starts=starts, used_paper_files=used_paper_files)

    meta_path = os.path.join(args.data, "index_meta.json")
    with open(meta_path) as fh:
        meta = json.load(fh)
    if args.no_calibrate:
        thresholds = {k: meta["thresholds"][k] for k in ("by_length", "pitch_search") if k in meta["thresholds"]}
    else:
        thresholds = calibrate(rows, LENGTHS, args.target_fpr)
        if has_search(rows):
            plain_keys = ("classic", "peaknet", "peaknet_margin", "peaknet_floor")
            before = [[row.get(k) for k in plain_keys] for row in meta.get("thresholds", {}).get("by_length", [])]
            if before != [[row[k] for k in plain_keys] for row in thresholds["by_length"]]:
                print("NOTE: the plain thresholds changed in this run. The pitch-search leads were measured against the old ones:\n"
                      "      run the evaluation once more so the search margin is calibrated against the new table.", flush=True)
            for row, margin in zip(thresholds["by_length"], calibrate_search(rows, LENGTHS, thresholds, pitch_search.MIN_SECONDS, args.search_target_fpr)):
                row["search_margin"] = margin
            thresholds["pitch_search"] = {
                "hypotheses_st": list(pitch_search.HYPOTHESES_ST), "min_seconds": pitch_search.MIN_SECONDS, "clear_lead": pitch_search.CLEAR_LEAD,
                "margin": thresholds["by_length"][-1]["search_margin"], "target_false_positive_rate": args.search_target_fpr,
                "method": "per clip length: the lead over its own threshold that the search's best pass reaches for unknown songs "
                          "the plain pass turned down, at the target rate",
            }
        last = thresholds["by_length"][-1]
        meta["thresholds"] = {
            **thresholds,
            # the 10 s values, for readers and as the fallback when no table is present
            "classic": last["classic"], "peaknet": last["peaknet"], "peaknet_margin": last["peaknet_margin"], "peaknet_floor": last["peaknet_floor"],
            "calibrated": True, "target_false_positive_rate": args.target_fpr,
            "method": "per clip length: quantiles of the scores given to unknown songs (query's own track removed from the database), all speeds pooled",
        }
        with open(meta_path, "w") as fh:
            json.dump(meta, fh, indent=1)

    engines = summarise(rows, speeds, LENGTHS, thresholds)
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dataset": {
            "name": "PeakNetFP time-stretched test set (Zenodo 10.5281/zenodo.15646861)",
            "tracks": n_eval_tracks,
            "queries_per_cell": n_eval_tracks * starts,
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

    # console table
    print(f"\n{len(rows):,} engine answers in {elapsed:.0f} s")
    for row in thresholds["by_length"]:
        print("  thresholds", row)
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
    "reference": "G. Cortes-Sebastia, B. Martin, E. Molina, X. Serra, R. Hennequin, \"PeakNetFP: Peak-based Neural Audio Fingerprinting Robust to Extreme Time Stretching\", ISMIR 2025 (arXiv:2506.21086)",
    "note": "The paper searches for the 500 test tracks hidden among 100,000 distractor tracks; our index holds the 500 tracks only. Our task is easier, so our numbers are not directly comparable and should be higher. The paper's per-cell values are only plotted (Fig. 4); the statements quoted here are from its text.",
    "claims": [
        {"text": "PeakNetFP reaches over 98% top-1 hit rate for 10-second queries at stretch factors from 0.7 to 1.4.", "source": "Sec. 4.2"},
        {"text": "At extreme factors (below 0.7 and above 1.4) its performance decreases a bit but stays over 90%.", "source": "Sec. 4.2"},
        {"text": "It needs queries of at least 5 seconds to stay systematically above 0.9 at extreme factors.", "source": "Sec. 4.2"},
        {"text": "The peak-hashing baseline QuadFP holds up for minor stretching (0.9 to 1.1) and falls to nearly zero at 0.5 and 2 (3.6% at 0.5).", "source": "Sec. 4.2"},
        {"text": "PeakNetFP has 169k trainable parameters, 100 times fewer than NeuralFP's 16.9M, and its input (256 three-dimensional peaks) is about 11 times smaller.", "source": "Sec. 4.2"},
        {"text": "Metric: top-1 hit rate, the number of hits at top-1 divided by the number of queries; the systems always return a match.", "source": "Sec. 4.1"},
    ],
}


if __name__ == "__main__":
    sys.exit(main())
