"""PeakNetFP search: Faiss retrieval + song-level sequence matching + speed estimate.

Follows the paper's retrieval (Sec. 3.3 and the authors' ``eval/eval_faiss.py``):

1. every 1 s query segment is looked up in a Faiss **IVF-PQ** index
   (256 lists, 64-byte codes, nprobe 40) and its 20 nearest database segments
   are retrieved;
2. tracks that collect hits become candidates;
3. each candidate is scored at **song level**: the mean similarity between the
   query segments and the database segments along a straight line in
   (query time, song time).

The slope of that line is the playback speed. At normal speed it is 1 (the
Shazam diagonal); a clip played 1.35x faster walks through the song 1.35x
faster, so the line is steeper. The authors estimate the slope from pairwise
ratios of segment ids; here it is found by scanning candidate slopes and
offsets over the exact similarity matrix (a small Hough transform) and then
refined by a weighted line fit, which also gives the speed read-out the app
shows.

Part of the PeakNetFP port - CC BY-NC-SA 4.0 (see package docstring).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

try:  # Faiss is the paper's search library; exact NumPy search is the fallback
    import faiss  # type: ignore
except Exception:  # pragma: no cover - only when faiss is not installed
    faiss = None

DB_HOP_S = 0.5      # the database is fingerprinted every 0.5 s, as in the paper


@dataclass(frozen=True)
class PeakNetConfig:
    top_k: int = 20              # Faiss neighbours per query segment (paper: 20)
    n_candidates: int = 8        # tracks re-scored exactly
    speed_min: float = 0.45      # search range for the playback speed
    speed_max: float = 2.25
    n_speeds: int = 121          # log-spaced -> ~1.3 % steps
    min_overlap: float = 0.6     # fraction of query segments that must fall inside the track
    min_segments_for_speed: int = 9   # below this (clips < 5 s) the slope is too uncertain to report
    # Decision rule (calibrated offline, see pipeline/evaluate.py). A clip is "found" when its score
    # clears `threshold` outright, or - for degraded audio whose similarities are lower across the
    # board - when it clears `floor` and beats the runner-up track by at least `margin`.
    threshold: float = 0.65
    margin: float = 0.12
    floor: float = 0.45
    # IVF-PQ parameters from the authors' get_index_faiss.py
    ivf_lists: int = 256
    pq_bytes: int = 64
    pq_bits: int = 8
    nprobe: int = 40


DEFAULT_CONFIG = PeakNetConfig()


class PeakNetIndex:
    """Fingerprint database: one 128-d vector per 0.5 s of every track."""

    def __init__(self, emb: np.ndarray, track_start: np.ndarray, index=None, cfg: PeakNetConfig = DEFAULT_CONFIG):
        emb = np.asarray(emb, dtype=np.float32)
        norm = np.linalg.norm(emb, axis=1, keepdims=True)
        self.emb = np.ascontiguousarray(emb / np.maximum(norm, 1e-12))
        self.track_start = np.asarray(track_start, dtype=np.int64)          # (T + 1,)
        self.n_tracks = len(self.track_start) - 1
        self.seg_track = np.repeat(np.arange(self.n_tracks), np.diff(self.track_start)).astype(np.int32)
        self.cfg = cfg
        self.index = index
        self.index_kind = "exact"
        if index is not None:
            self.index_kind = "IVFPQ"

    # ------------------------------------------------------------- build / io

    @classmethod
    def build(cls, per_track_embeddings, cfg: PeakNetConfig = DEFAULT_CONFIG, seed: int = 13) -> "PeakNetIndex":
        embs = [np.asarray(e, dtype=np.float32) for e in per_track_embeddings]
        track_start = np.concatenate([[0], np.cumsum([len(e) for e in embs])])
        emb = np.concatenate(embs, axis=0)
        self = cls(emb, track_start, None, cfg)
        self.index = self._train_faiss(seed)
        self.index_kind = "IVFPQ" if self.index is not None else "exact"
        return self

    def _train_faiss(self, seed: int):
        if faiss is None:
            return None
        d = self.emb.shape[1]
        n = len(self.emb)
        # Faiss wants ~39 training vectors per centroid; shrink the list count for small libraries
        lists = int(min(self.cfg.ivf_lists, max(1, n // 39)))
        if n < 256 * 39:           # too few vectors to train 8-bit product quantisers
            return None
        quantizer = faiss.IndexFlatL2(d)
        index = faiss.IndexIVFPQ(quantizer, d, lists, self.cfg.pq_bytes, self.cfg.pq_bits)
        index.cp.seed = seed
        index.pq.cp.seed = seed
        index.train(self.emb)
        index.add(self.emb)
        index.nprobe = min(self.cfg.nprobe, lists)
        return index

    def save(self, npz_path: str, faiss_path: str | None = None) -> None:
        np.savez_compressed(npz_path, emb=self.emb.astype(np.float16), track_start=self.track_start)
        if faiss_path and self.index is not None:
            faiss.write_index(self.index, faiss_path)

    @classmethod
    def load(cls, npz_path: str, faiss_path: str | None = None, cfg: PeakNetConfig = DEFAULT_CONFIG) -> "PeakNetIndex":
        with np.load(npz_path) as z:
            emb, track_start = z["emb"].astype(np.float32), z["track_start"]
        index = None
        if faiss is not None and faiss_path:
            import os

            if os.path.exists(faiss_path):
                index = faiss.read_index(faiss_path)
                index.nprobe = min(cfg.nprobe, index.nlist)
        return cls(emb, track_start, index, cfg)

    def __len__(self) -> int:
        return int(len(self.emb))

    # ----------------------------------------------------------------- search

    def _retrieve(self, q: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        """Top-k database segments per query segment -> (similarity, ids), each (n, k)."""
        k = min(k, len(self.emb))
        if self.index is not None:
            dist, ids = self.index.search(np.ascontiguousarray(q, dtype=np.float32), k)
            sim = 1.0 - dist / 2.0          # unit vectors: |a-b|^2 = 2 - 2 a.b
            return sim, ids
        full = q @ self.emb.T
        ids = np.argpartition(-full, k - 1, axis=1)[:, :k]
        sim = np.take_along_axis(full, ids, axis=1)
        order = np.argsort(-sim, axis=1)
        return np.take_along_axis(sim, order, axis=1), np.take_along_axis(ids, order, axis=1)

    def match(self, q: np.ndarray, query_hop_s: float = DB_HOP_S, top_k: int = 5, debug: bool = False,
              exclude: int | None = None) -> dict:
        """Identify a clip from its segment fingerprints ``q`` (n, 128).

        ``exclude`` removes one track from the database for this query - its
        segments are dropped *before* the neighbours are chosen - so the
        evaluation can ask "what if this song were not in the library?".
        """
        cfg = self.cfg
        q = np.asarray(q, dtype=np.float32)
        n = len(q)
        result = {"candidates": [], "score": 0.0, "speed": None, "offset_s": None, "line": None, "fit": None, "n_segments": int(n), "debug": None}
        if debug:
            result["debug"] = {"matches": []}
        if n == 0 or len(self.emb) == 0:
            return result

        # 1) segment-level retrieval
        if exclude is None:
            sim, ids = self._retrieve(q, cfg.top_k)
        else:
            extra = int(self.track_start[exclude + 1] - self.track_start[exclude])
            sim, ids = self._retrieve(q, cfg.top_k + extra)
            keep = (ids >= 0) & (self.seg_track[np.maximum(ids, 0)] != exclude)
            first = np.argsort(~keep, axis=1, kind="stable")[:, : cfg.top_k]     # the best k that are not excluded
            sim = np.take_along_axis(sim, first, axis=1)
            ids = np.where(np.take_along_axis(keep, first, axis=1), np.take_along_axis(ids, first, axis=1), -1)
        valid = ids >= 0
        rows = np.repeat(np.arange(n), sim.shape[1]).reshape(sim.shape)[valid]
        hit_ids = ids[valid]
        hit_sim = sim[valid]
        hit_trk = self.seg_track[hit_ids]

        # 2) candidate tracks: sum over query segments of the best hit in that track
        order = np.argsort(-hit_sim, kind="stable")
        key = rows[order].astype(np.int64) * self.n_tracks + hit_trk[order]
        _, first = np.unique(key, return_index=True)
        best_rows = order[first]
        votes = np.bincount(hit_trk[best_rows], weights=np.maximum(hit_sim[best_rows], 0.0), minlength=self.n_tracks)
        cand = np.argsort(-votes, kind="stable")[: cfg.n_candidates]
        cand = cand[votes[cand] > 0]
        if len(cand) == 0:
            return result

        # 3) song-level score along the best line, per candidate
        scored = []
        for t in cand:
            s, e = int(self.track_start[t]), int(self.track_start[t + 1])
            sim_matrix = q @ self.emb[s:e].T                       # (n query segments, L song segments)
            fit = fit_line(sim_matrix, query_hop_s, cfg)
            scored.append((int(t), fit))
        scored.sort(key=lambda item: -item[1]["score"])

        result["candidates"] = [(t, float(f["score"])) for t, f in scored[:top_k]]
        best_t, best = scored[0]
        result["score"] = float(best["score"])
        result["offset_s"] = best["offset_s"]
        if best["speed"] is not None:
            result["speed"] = float(best["speed"])
            result["line"] = {"slope": float(best["speed"]), "intercept_s": float(best["offset_s"])}
        if best["slope"] is not None:
            # the fitted line even when the clip is too short for its slope to be reported as a speed:
            # still good enough to say which stretch of the song the clip covers
            result["fit"] = {"slope": float(best["slope"]), "intercept_s": float(best["offset_s"])}

        if debug:
            m = hit_trk == best_t
            seg_pos = hit_ids[m] - self.track_start[best_t]
            result["debug"]["matches"] = [
                [round(float(r) * query_hop_s, 3), round(float(p) * DB_HOP_S, 3), round(float(sv), 3)]
                for r, p, sv in zip(rows[m], seg_pos, hit_sim[m])
            ]
        return result


def fit_line(sim: np.ndarray, query_hop_s: float, cfg: PeakNetConfig = DEFAULT_CONFIG) -> dict:
    """Find the line  t_song = speed * t_query + offset  with the highest mean similarity.

    ``sim[i, j]`` is the similarity between query segment ``i`` (starting at
    ``i * query_hop_s``) and song segment ``j`` (starting at ``j * 0.5 s``).
    Returns the score (mean similarity along the line), the speed (slope) and
    the offset in seconds. For a single segment only the best cell is used.
    """
    n, length = sim.shape
    if n == 1:
        j = int(np.argmax(sim[0]))
        return {"score": float(sim[0, j]), "speed": None, "slope": None, "offset_s": float(j * DB_HOP_S)}

    i = np.arange(n, dtype=np.float64)
    min_valid = max(2, int(np.ceil(cfg.min_overlap * n)))
    speeds = np.geomspace(cfg.speed_min, cfg.speed_max, cfg.n_speeds)
    best = (-np.inf, 1.0, 0.0)                     # score, slope a (song segments per query segment), intercept b
    rows = np.arange(n)[None, :]
    for speed in speeds:
        a = speed * query_hop_s / DB_HOP_S
        b = np.arange(-a * (n - 1), length, 0.5)   # every intercept on a half-segment grid
        j = np.rint(a * i[None, :] + b[:, None]).astype(np.int64)        # (n_b, n)
        ok = (j >= 0) & (j < length)
        vals = np.where(ok, sim[rows, np.clip(j, 0, length - 1)], 0.0)
        count = ok.sum(axis=1)
        score = np.where(count >= min_valid, vals.sum(axis=1) / np.maximum(count, 1), -np.inf)
        k = int(np.argmax(score))
        if score[k] > best[0]:
            best = (float(score[k]), float(a), float(b[k]))

    score, a, b = best
    if not np.isfinite(score):                     # clip does not fit inside the track at any slope
        j = np.argmax(sim, axis=1)
        return {"score": float(sim[np.arange(n), j].mean()), "speed": None, "slope": None, "offset_s": float(j[0] * DB_HOP_S)}

    a, b = _refine(sim, a, b)
    j = np.rint(a * i + b).astype(np.int64)
    ok = (j >= 0) & (j < length)
    if ok.sum() >= min_valid:
        score = float(sim[np.arange(n)[ok], j[ok]].mean())

    speed = a * DB_HOP_S / query_hop_s
    report_speed = n >= cfg.min_segments_for_speed
    return {
        "score": score,
        "speed": float(np.clip(speed, 0.4, 2.5)) if report_speed else None,
        "slope": float(np.clip(speed, 0.4, 2.5)),
        "offset_s": float(b * DB_HOP_S),
    }


def _refine(sim: np.ndarray, a: float, b: float, iterations: int = 3) -> tuple[float, float]:
    """Sub-segment refinement of the line by a weighted least-squares fit.

    Around the coarse line, each query segment votes for the song position
    where its similarity peaks (parabolic interpolation between neighbouring
    song segments); the line is then refitted to those votes, down-weighting
    weak and off-line segments.
    """
    n, length = sim.shape
    i = np.arange(n, dtype=np.float64)
    for _ in range(iterations):
        centre = a * i + b
        pos = np.full(n, np.nan)
        weight = np.zeros(n)
        for r in range(n):
            lo = int(max(0, np.floor(centre[r]) - 2))
            hi = int(min(length - 1, np.ceil(centre[r]) + 2))
            if hi < lo:
                continue
            window = sim[r, lo : hi + 1]
            k = int(np.argmax(window))
            j = lo + k
            peak = float(window[k])
            if peak <= 0:
                continue
            frac = 0.0
            if 0 < j < length - 1:
                left, right = float(sim[r, j - 1]), float(sim[r, j + 1])
                denom = left - 2.0 * peak + right
                if denom < -1e-9:
                    frac = float(np.clip(0.5 * (left - right) / denom, -0.5, 0.5))
            pos[r] = j + frac
            weight[r] = peak
        good = np.isfinite(pos) & (weight > 0)
        if good.sum() < 3:
            return a, b
        resid = np.abs(pos - (a * i + b))
        good &= resid <= 1.0
        if good.sum() < 3 or np.ptp(i[good]) < 2:
            return a, b
        w = weight[good] ** 2
        x, y = i[good], pos[good]
        xm, ym = np.average(x, weights=w), np.average(y, weights=w)
        var = np.average((x - xm) ** 2, weights=w)
        if var < 1e-9:
            return a, b
        a_new = float(np.average((x - xm) * (y - ym), weights=w) / var)
        b_new = float(ym - a_new * xm)
        if not np.isfinite(a_new) or a_new <= 0:
            return a, b
        a, b = a_new, b_new
    return a, b


def decision_threshold(runner_up: float, threshold: float, margin: float, floor: float) -> float:
    """The score a clip must reach to be reported as found, given the runner-up track's score.

    ``min(threshold, max(floor, runner_up + margin))``: either clearly similar in
    absolute terms, or clearly ahead of every other track. The three numbers are
    calibrated per clip length (short clips need stricter values).
    """
    return float(min(threshold, max(floor, runner_up + margin)))


def confidence(score: float, threshold: float) -> float:
    """Map a mean cosine similarity to 0..1 (0.5 exactly at the threshold)."""
    return float(1.0 / (1.0 + np.exp(-(score - threshold) / 0.06)))
