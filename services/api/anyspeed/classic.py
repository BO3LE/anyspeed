"""Classic engine - Shazam-style audio fingerprinting.

Implements the algorithm of A. Wang, "An Industrial-Strength Audio Search
Algorithm" (ISMIR 2003) / "The Shazam Music Recognition Service" (CACM 2006):

1. **Constellation map** (Sec. 2.1) - keep only spectrogram peaks: points with
   more energy than all their neighbours, thinned by a density criterion.
2. **Combinatorial hashing** (Sec. 2.2) - pair each anchor peak with peaks in a
   target zone ahead of it; each pair gives a hash ``[f1 : f2 : dt]`` stored
   with the anchor time ``t1`` and the track id. The (hash, value) records are
   sorted by hash.
3. **Searching and scoring** (Sec. 2.3) - look every query hash up, group the
   hits by track, histogram ``t_database - t_sample``; the height of the
   tallest bin is the score. A real match shows up as a diagonal of slope 1 in
   the (sample time, database time) scatter plot.

This engine is the project's *baseline*. Step 3 assumes the clip is played at
the original speed: change the speed and ``dt`` no longer matches and the
diagonal tilts away from slope 1. That weakness is deliberate here - it is the
problem the PeakNetFP engine solves - so no tempo compensation is added.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import SAMPLE_RATE
from .dsp import HOP, N_FFT, max_filter_2d, stft_magnitude

FRAMES_PER_SECOND = SAMPLE_RATE / HOP        # 31.25
SECONDS_PER_FRAME = HOP / SAMPLE_RATE        # 0.032
HZ_PER_BIN = SAMPLE_RATE / N_FFT             # 7.8125

# bit layout of the 24-bit hash [f1 : f2 : dt]
F_BITS = 9            # frequency bin 0..511
DT_BITS = 6           # time difference 1..63 frames (32 ms .. 2 s)
# value word: [track id : anchor frame]
T_BITS = 14           # anchor frame 0..16383  (up to ~8.7 minutes per track)
T_MASK = (1 << T_BITS) - 1


@dataclass(frozen=True)
class ClassicConfig:
    # constellation
    peak_half_freq: int = 10        # local maximum over +-10 bins  (~ +-78 Hz)
    peak_half_time: int = 3         # ... and +-3 frames            (~ +-96 ms)
    min_bin: int = 12               # ignore content below ~94 Hz
    peaks_per_second: int = 24      # density criterion
    floor_db: float = 70.0          # ignore peaks more than this far below the clip maximum
    # target zone
    fan_out: int = 8                # pairs generated per anchor
    dt_min: int = 1
    dt_max: int = (1 << DT_BITS) - 1
    df_max: int = 160               # bins (~ +-1250 Hz)
    # scoring
    threshold: int = 10             # minimum aligned hashes to call it a match (calibrated offline)


DEFAULT_CONFIG = ClassicConfig()


# ----------------------------------------------------------------------------
# fingerprinting
# ----------------------------------------------------------------------------

def constellation(x: np.ndarray, cfg: ClassicConfig = DEFAULT_CONFIG) -> tuple[np.ndarray, np.ndarray]:
    """Return the constellation map of a clip as ``(frames, bins)`` sorted by time."""
    mag = stft_magnitude(x)[:, : 1 << F_BITS]                    # (T, 512) - drop the Nyquist bin
    if mag.shape[0] == 0:
        return np.zeros(0, np.int32), np.zeros(0, np.int32)
    level = 20.0 * np.log10(np.maximum(mag, 1e-6))               # dB
    level[:, : cfg.min_bin] = -np.inf

    peak = level == max_filter_2d(level, cfg.peak_half_time, cfg.peak_half_freq)
    top = float(level.max())
    peak &= level > max(top - cfg.floor_db, -100.0)              # silence produces no peaks
    t, f = np.nonzero(peak)
    if len(t) == 0:
        return np.zeros(0, np.int32), np.zeros(0, np.int32)

    # density criterion: at most N strongest peaks in each one-second strip
    amp = level[t, f]
    block = (t / FRAMES_PER_SECOND).astype(np.int64)
    order = np.lexsort((-amp, block))                            # by block, strongest first
    block_sorted = block[order]
    first = np.r_[True, block_sorted[1:] != block_sorted[:-1]]
    start_of_block = np.maximum.accumulate(np.where(first, np.arange(len(order)), 0))
    rank = np.arange(len(order)) - start_of_block
    keep = order[rank < cfg.peaks_per_second]

    t, f = t[keep], f[keep]
    order = np.lexsort((f, t))                                   # by time, then frequency
    return t[order].astype(np.int32), f[order].astype(np.int32)


def hashes_from_peaks(t: np.ndarray, f: np.ndarray, cfg: ClassicConfig = DEFAULT_CONFIG) -> tuple[np.ndarray, np.ndarray]:
    """Combinatorial hashing. Returns ``(hash, anchor_frame)`` arrays."""
    n = len(t)
    if n < 2:
        return np.zeros(0, np.uint32), np.zeros(0, np.int32)

    taken = np.zeros(n, dtype=np.int32)       # pairs already generated per anchor
    out_h: list[np.ndarray] = []
    out_t: list[np.ndarray] = []
    for k in range(1, n):
        i = np.arange(n - k)
        j = i + k
        dt = t[j] - t[i]
        if not np.any(dt <= cfg.dt_max):
            break                              # every later peak is past the target zone
        ok = (dt >= cfg.dt_min) & (dt <= cfg.dt_max) & (np.abs(f[j] - f[i]) <= cfg.df_max) & (taken[i] < cfg.fan_out)
        if not np.any(ok):
            continue
        ii, jj = i[ok], j[ok]
        taken[ii] += 1
        h = (f[ii].astype(np.uint32) << (F_BITS + DT_BITS)) | (f[jj].astype(np.uint32) << DT_BITS) | dt[ok].astype(np.uint32)
        out_h.append(h)
        out_t.append(t[ii])
    if not out_h:
        return np.zeros(0, np.uint32), np.zeros(0, np.int32)
    return np.concatenate(out_h), np.concatenate(out_t).astype(np.int32)


def fingerprint(x: np.ndarray, cfg: ClassicConfig = DEFAULT_CONFIG):
    """Clip -> (hashes, anchor_frames, peak_frames, peak_bins)."""
    t, f = constellation(x, cfg)
    h, t1 = hashes_from_peaks(t, f, cfg)
    return h, t1, t, f


# ----------------------------------------------------------------------------
# index
# ----------------------------------------------------------------------------

class ClassicIndex:
    """The database: 64-bit records (32-bit hash, 32-bit track/time), sorted by hash."""

    def __init__(self, hashes: np.ndarray, values: np.ndarray, n_tracks: int, cfg: ClassicConfig = DEFAULT_CONFIG):
        self.hashes = np.ascontiguousarray(hashes, dtype=np.uint32)
        self.values = np.ascontiguousarray(values, dtype=np.uint32)
        self.n_tracks = int(n_tracks)
        self.cfg = cfg

    @classmethod
    def build(cls, clips, cfg: ClassicConfig = DEFAULT_CONFIG) -> "ClassicIndex":
        """Build from an iterable of 8 kHz clips; position in the iterable is the track index."""
        all_h, all_v = [], []
        n_tracks = 0
        for track_idx, x in enumerate(clips):
            h, t1, _, _ = fingerprint(x, cfg)
            if len(t1) and int(t1.max()) > T_MASK:
                raise ValueError(f"track {track_idx} is longer than {T_MASK * SECONDS_PER_FRAME:.0f} s")
            all_h.append(h)
            all_v.append((np.uint32(track_idx) << T_BITS) | t1.astype(np.uint32))
            n_tracks += 1
        hashes = np.concatenate(all_h) if all_h else np.zeros(0, np.uint32)
        values = np.concatenate(all_v) if all_v else np.zeros(0, np.uint32)
        order = np.argsort(hashes, kind="stable")
        return cls(hashes[order], values[order], n_tracks, cfg)

    def save(self, path: str) -> None:
        np.savez_compressed(path, hashes=self.hashes, values=self.values, n_tracks=np.int64(self.n_tracks))

    @classmethod
    def load(cls, path: str, cfg: ClassicConfig = DEFAULT_CONFIG) -> "ClassicIndex":
        with np.load(path) as z:
            return cls(z["hashes"], z["values"], int(z["n_tracks"]), cfg)

    def __len__(self) -> int:
        return int(len(self.hashes))

    # ------------------------------------------------------------------ search

    def match(self, x: np.ndarray, top_k: int = 5, debug: bool = False, exclude: int | None = None) -> dict:
        """Identify a clip. Returns a plain dict (see ``docs/API_CONTRACT.md``).

        ``exclude`` hides one track from the search (used to simulate a song
        that is not in the library).
        """
        cfg = self.cfg
        qh, qt, pk_t, pk_f = fingerprint(x, cfg)
        result = {
            "candidates": [],            # [(track_idx, score)]
            "score": 0,
            "offset_frames": None,
            "n_peaks": int(len(pk_t)),
            "n_hashes": int(len(qh)),
            "n_hash_hits": 0,
            "debug": None,
        }
        if debug:
            result["debug"] = {"peaks": _peaks_for_plot(pk_t, pk_f), "matches": [], "histogram": {"bin_s": SECONDS_PER_FRAME, "offsets_s": [], "counts": []}}
        if len(qh) == 0 or len(self.hashes) == 0:
            return result

        # 1) look every sample hash up in the sorted database
        lo = np.searchsorted(self.hashes, qh, side="left")
        hi = np.searchsorted(self.hashes, qh, side="right")
        cnt = hi - lo
        result["n_hash_hits"] = int(np.count_nonzero(cnt))
        total = int(cnt.sum())
        if total == 0:
            return result
        q_idx = np.repeat(np.arange(len(qh)), cnt)
        db_pos = np.repeat(lo, cnt) + (np.arange(total) - np.repeat(np.cumsum(cnt) - cnt, cnt))
        vals = self.values[db_pos]
        trk = (vals >> T_BITS).astype(np.int64)
        t_db = (vals & T_MASK).astype(np.int64)
        t_q = qt[q_idx].astype(np.int64)

        # 2) per track, histogram the offsets  delta = t_database - t_sample
        shift = int(qt.max()) + 1                      # makes delta non-negative
        width = shift + T_MASK + 2
        key = trk * width + (t_db - t_q + shift)
        uniq, counts = np.unique(key, return_counts=True)
        # the sample is not frame-aligned with the database, so a true offset
        # straddles two neighbouring bins: score a bin together with its right neighbour
        nxt = np.searchsorted(uniq, uniq + 1)
        nxt_ok = (nxt < len(uniq)) & (uniq[np.minimum(nxt, len(uniq) - 1)] == uniq + 1)
        pair = counts + np.where(nxt_ok, counts[np.minimum(nxt, len(uniq) - 1)], 0)
        key_trk = uniq // width

        # 3) the score of a track is its tallest (paired) bin
        best_per_track = np.zeros(self.n_tracks, dtype=np.int64)
        np.maximum.at(best_per_track, key_trk, pair)
        if exclude is not None:
            best_per_track[exclude] = 0
        order = np.argsort(-best_per_track, kind="stable")[:top_k]
        order = order[best_per_track[order] > 0]
        result["candidates"] = [(int(i), int(best_per_track[i])) for i in order]
        if len(order) == 0:
            return result

        best = int(order[0])
        result["score"] = int(best_per_track[best])
        sel = np.nonzero(key_trk == best)[0]
        top_bin = sel[int(np.argmax(pair[sel]))]
        best_delta = int(uniq[top_bin] % width) - shift
        # centre of mass of the two paired bins, for a sub-frame offset
        if nxt_ok[top_bin]:
            c0, c1 = int(counts[top_bin]), int(counts[nxt[top_bin]])
            result["offset_frames"] = best_delta + c1 / max(c0 + c1, 1)
        else:
            result["offset_frames"] = float(best_delta)

        if debug:
            m = trk == best
            tq_b, td_b = t_q[m], t_db[m]
            if len(tq_b) > 500:
                pick = np.linspace(0, len(tq_b) - 1, 500).astype(int)
                tq_b, td_b = tq_b[pick], td_b[pick]
            result["debug"]["matches"] = [
                [round(float(a) * SECONDS_PER_FRAME, 3), round(float(b) * SECONDS_PER_FRAME, 3)] for a, b in zip(tq_b, td_b)
            ]
            deltas = (uniq[sel] % width) - shift
            c = counts[sel]
            if len(deltas) > 240:                       # keep the tallest bins, in offset order
                keep = np.sort(np.argsort(-c, kind="stable")[:240])
                deltas, c = deltas[keep], c[keep]
            result["debug"]["histogram"] = {
                "bin_s": SECONDS_PER_FRAME,
                "offsets_s": [round(float(d) * SECONDS_PER_FRAME, 3) for d in deltas],
                "counts": [int(v) for v in c],
            }
        return result


def _peaks_for_plot(t: np.ndarray, f: np.ndarray, limit: int = 800) -> list[list[float]]:
    if len(t) > limit:
        pick = np.linspace(0, len(t) - 1, limit).astype(int)
        t, f = t[pick], f[pick]
    return [[round(float(a) * SECONDS_PER_FRAME, 3), round(float(b) * HZ_PER_BIN, 1)] for a, b in zip(t, f)]


def confidence(score: float, threshold: float) -> float:
    """Map an aligned-hash count to 0..1 (0.5 exactly at the threshold)."""
    if threshold <= 0:
        return 0.0
    return float(1.0 - 2.0 ** (-max(score, 0.0) / threshold))
