"""Recognizer: runs both engines on one clip and builds the API response."""

from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime, timezone

import numpy as np

from . import SAMPLE_RATE, __version__
from . import classic as classic_engine
from .audio import AudioError, decode_wav, rms_db, to_engine_rate
from .classic import ClassicIndex
from .peaknet import PeakNetFP, PeakNetIndex
from .pitch import PitchProfiles
from .pitch_search import REFINE_MAX_ST, REFINE_MIN_ST, PitchSearchConfig, hypothesis_length, tempo_factor, undo_shift
from .peaknet import search as peaknet_search
from .peaknet.frontend import NPEAKS, SEGMENT_HOP, peaks_for_plot, peaks_from_audio

MIN_SECONDS = 1.0
MAX_SECONDS = 30.0
SILENCE_DB = -60.0
ENGINES = ("classic", "peaknet")
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


class ClipError(ValueError):
    """A problem with the uploaded clip; ``code`` is the API error code."""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.status = status


def new_run_id(now_ms: int | None = None) -> str:
    """Time-sortable id: 'run_' + 10 chars of time + 10 random chars (ULID layout)."""
    ms = int(time.time() * 1000) if now_ms is None else now_ms
    t = "".join(_CROCKFORD[(ms >> (5 * i)) & 31] for i in range(9, -1, -1))
    r = "".join(secrets.choice(_CROCKFORD) for _ in range(10))
    return f"run_{t}{r}"


class DecisionTable:
    """Found / not-found thresholds, as a function of clip length.

    ``pipeline/evaluate.py`` calibrates them at the paper's clip lengths
    (2, 3, 5, 6, 10 s) and stores them in ``index_meta.json``. Short clips give
    wrong tracks more room to score well by chance, so they need stricter
    values. Between calibrated lengths the values are interpolated; below the
    shortest they are held; above the longest the PeakNetFP values are held and
    the Classic threshold keeps growing at its last slope (a longer clip has
    more hashes, hence more chance alignments).
    """

    def __init__(self, thresholds: dict):
        d = peaknet_search.DEFAULT_CONFIG
        rows = sorted(thresholds.get("by_length") or [], key=lambda r: r["seconds"])
        if not rows:                                   # uncalibrated: one set of values for every length
            rows = [{"seconds": 10.0, "classic": thresholds.get("classic", classic_engine.DEFAULT_CONFIG.threshold),
                     "peaknet": thresholds.get("peaknet", d.threshold), "peaknet_margin": thresholds.get("peaknet_margin", d.margin),
                     "peaknet_floor": thresholds.get("peaknet_floor", d.floor)}]
        self.seconds = np.array([r["seconds"] for r in rows], dtype=np.float64)
        self.table = {k: np.array([r[k] for r in rows], dtype=np.float64) for k in ("classic", "peaknet", "peaknet_margin", "peaknet_floor")}
        # What a pitch hypothesis must have on top of its own threshold (pitch_search.py); one value when not tabulated.
        search_margin = float((thresholds.get("pitch_search") or {}).get("margin") or 0.0)
        self.table["search_margin"] = np.array([r.get("search_margin", search_margin) for r in rows], dtype=np.float64)

    def at(self, seconds: float) -> dict:
        out = {k: float(np.interp(seconds, self.seconds, v)) for k, v in self.table.items()}
        if len(self.seconds) >= 2 and seconds > self.seconds[-1]:
            slope = (self.table["classic"][-1] - self.table["classic"][-2]) / (self.seconds[-1] - self.seconds[-2])
            out["classic"] += max(0.0, float(slope)) * (seconds - float(self.seconds[-1]))
        out["classic"] = float(np.ceil(out["classic"] - 1e-9))        # an aligned-hash count is a whole number
        return out

    def peaknet_threshold(self, seconds: float, runner_up: float) -> float:
        t = self.at(seconds)
        return peaknet_search.decision_threshold(runner_up, t["peaknet"], t["peaknet_margin"], t["peaknet_floor"])


class PeakNetPass:
    """One run of the network and its search over one version of a clip."""

    def __init__(self, st: float, seconds: float, r: dict, threshold: float, audio, points):
        self.st = float(st)             # the pitch shift that was undone first (0 = the clip as uploaded)
        self.seconds = seconds          # length of the version this pass saw
        self.r = r                      # PeakNetIndex.match result
        self.threshold = threshold      # the score it needs to be reported as found (before any search margin)
        self.audio = audio              # () -> the samples this pass saw
        self.points = points            # its peaks (None when the fingerprints were supplied)

    @property
    def score(self) -> float:
        return float(self.r["score"])

    @property
    def lead(self) -> float:
        """How far the score is above what it needs; -inf when no track was a candidate at all."""
        return self.score - self.threshold if self.r["candidates"] else float("-inf")

    @property
    def top(self) -> int | None:
        return self.r["candidates"][0][0] if self.r["candidates"] else None


class Recognizer:
    def __init__(self, data_dir: str, audio_base_url: str | None = None):
        self.data_dir = data_dir
        self.audio_base_url = (audio_base_url or "").rstrip("/") or None

        with open(os.path.join(data_dir, "tracks.json"), encoding="utf-8") as fh:
            raw_tracks = json.load(fh)
        self.tracks = [self._public_track(t) for t in raw_tracks]
        self.track_by_id = {t["id"]: t for t in self.tracks}
        self.genres = sorted({t["genre"] for t in self.tracks if t["genre"]})
        self._search_text = [f"{t['title']} {t['artist']} {t['album'] or ''}".lower() for t in self.tracks]

        self.meta = {}
        meta_path = os.path.join(data_dir, "index_meta.json")
        if os.path.exists(meta_path):
            with open(meta_path) as fh:
                self.meta = json.load(fh)
        thresholds = self.meta.get("thresholds", {})
        self.decision = DecisionTable(thresholds)
        # Our own addition around the network (see pitch_search.py); off until evaluate.py has calibrated its margin.
        self.search = PitchSearchConfig.from_thresholds(thresholds)

        self.classic = ClassicIndex.load(os.path.join(data_dir, "classic_index.npz"), classic_engine.DEFAULT_CONFIG)
        self.model = PeakNetFP.load(os.path.join(data_dir, "peaknet_weights.npz"))
        self.peaknet = PeakNetIndex.load(os.path.join(data_dir, "peaknet_db.npz"), os.path.join(data_dir, "peaknet.faiss"), peaknet_search.DEFAULT_CONFIG)

        if self.classic.n_tracks != len(self.tracks) or self.peaknet.n_tracks != len(self.tracks):
            raise RuntimeError("index files do not match tracks.json - rebuild with pipeline/build_index.py")

        # Optional: without these reference spectra the pitch offset is simply not estimated.
        self.pitch = None
        pitch_path = os.path.join(data_dir, "pitch_profiles.npz")
        if os.path.exists(pitch_path):
            self.pitch = PitchProfiles.load(pitch_path)
            if self.pitch.n_tracks != len(self.tracks):
                raise RuntimeError("pitch_profiles.npz does not match tracks.json - rebuild with pipeline/build_pitch_profiles.py")

        self.eval = None
        eval_path = os.path.join(data_dir, "eval.json")
        if os.path.exists(eval_path):
            with open(eval_path) as fh:
                self.eval = json.load(fh)

    # ------------------------------------------------------------------ library

    def _public_track(self, t: dict) -> dict:
        audio_url = f"{self.audio_base_url}/{t['audio_file']}" if self.audio_base_url and t.get("audio_file") else None
        return {
            "id": t["id"],
            "title": t["title"],
            "artist": t["artist"],
            "album": t.get("album"),
            "genre": t.get("genre"),
            "duration_s": t["duration_s"],
            "license": t["license"],
            "fma_url": t.get("fma_url"),
            "audio_url": audio_url,
        }

    def list_tracks(self, q: str | None = None, genre: str | None = None, limit: int = 50, offset: int = 0) -> dict:
        idx = range(len(self.tracks))
        if genre:
            idx = [i for i in idx if self.tracks[i]["genre"] == genre]
        if q:
            words = q.lower().split()
            idx = [i for i in idx if all(w in self._search_text[i] for w in words)]
        idx = list(idx)
        return {"total": len(idx), "genres": self.genres, "items": [self.tracks[i] for i in idx[offset : offset + limit]]}

    def health(self) -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "engines": {
                "classic": {"ready": True, "tracks": self.classic.n_tracks, "hashes": len(self.classic)},
                "peaknet": {
                    "ready": True,
                    "tracks": self.peaknet.n_tracks,
                    "segments": len(self.peaknet),
                    "index": self.peaknet.index_kind,
                    "params": self.model.n_params,
                    "pitch": self.pitch is not None,
                    "pitch_search": self.search is not None,
                },
            },
        }

    def stats(self, runs_total: int | None = None) -> dict:
        seconds = float(self.meta.get("seconds_indexed") or sum(t["duration_s"] for t in self.tracks))
        return {
            "tracks": len(self.tracks),
            "hours_indexed": round(seconds / 3600.0, 2),
            "segments": len(self.peaknet),
            "hashes": len(self.classic),
            "model_params": self.model.n_params,
            "embedding_dim": int(self.peaknet.emb.shape[1]),
            "runs_total": runs_total,
        }

    # ----------------------------------------------------------------- identify

    def load_clip(self, wav_bytes: bytes) -> tuple[np.ndarray, float]:
        """Decode + resample. Returns (samples at 8 kHz, decode time in ms)."""
        t0 = time.perf_counter()
        try:
            x, sr = decode_wav(wav_bytes)
        except AudioError as exc:
            raise ClipError("bad_audio", f"Could not read the audio: {exc}. Send a WAV file.", 415) from exc
        x = to_engine_rate(x, sr)
        if len(x) < MIN_SECONDS * SAMPLE_RATE:
            raise ClipError("clip_too_short", f"The clip is {len(x) / SAMPLE_RATE:.1f} s long; at least {MIN_SECONDS:.0f} s is needed.")
        x = x[: int(MAX_SECONDS * SAMPLE_RATE)]
        return x, (time.perf_counter() - t0) * 1000.0

    def identify(self, wav_bytes: bytes, source: str = "file", debug: bool = True, engines=ENGINES, truth: dict | None = None) -> dict:
        t_start = time.perf_counter()
        x, decode_ms = self.load_clip(wav_bytes)
        return self.identify_samples(x, source=source, debug=debug, engines=engines, truth=truth, decode_ms=decode_ms, t_start=t_start)

    def identify_samples(self, x: np.ndarray, source: str = "file", debug: bool = True, engines=ENGINES, truth: dict | None = None,
                         decode_ms: float = 0.0, t_start: float | None = None) -> dict:
        t_start = time.perf_counter() if t_start is None else t_start
        level = rms_db(x)
        silent = level < SILENCE_DB

        results = {}
        seconds = len(x) / SAMPLE_RATE
        results["classic"] = self._run_classic(x, debug) if ("classic" in engines and not silent) else self._empty("classic", debug, seconds)
        results["peaknet"] = self._run_peaknet(x, debug) if ("peaknet" in engines and not silent) else self._empty("peaknet", debug, seconds)

        c, p = results["classic"], results["peaknet"]
        if c["matched"] and p["matched"]:
            agreement = "both_same" if c["track"]["id"] == p["track"]["id"] else "disagree"
        elif p["matched"]:
            agreement = "peaknet_only"
        elif c["matched"]:
            agreement = "classic_only"
        else:
            agreement = "none"

        return {
            "id": new_run_id(),
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "clip": {"duration_s": round(len(x) / SAMPLE_RATE, 3), "sample_rate": SAMPLE_RATE, "rms_db": round(level, 1), "source": source},
            "truth": truth,
            "engines": results,
            "agreement": agreement,
            "timing_ms": {
                "decode": round(decode_ms, 1),
                "classic": c["latency_ms"],
                "peaknet": p["latency_ms"],
                "total": round((time.perf_counter() - t_start) * 1000.0, 1),
            },
        }

    def _candidates(self, pairs) -> list[dict]:
        out = []
        for idx, score in pairs:
            t = self.tracks[idx]
            out.append({"track_id": t["id"], "title": t["title"], "artist": t["artist"], "score": round(float(score), 4)})
        return out

    def _empty(self, engine: str, debug: bool, seconds: float = 10.0) -> dict:
        t = self.decision.at(seconds)
        thr = t["classic"] if engine == "classic" else t["peaknet"]
        if not debug:
            dbg = None
        elif engine == "classic":
            dbg = {"n_peaks": 0, "n_hashes": 0, "n_hash_hits": 0, "peaks": [], "matches": [], "histogram": {"bin_s": classic_engine.SECONDS_PER_FRAME, "offsets_s": [], "counts": []}}
        else:
            dbg = {"n_segments": 0, "n_peaks": NPEAKS, "peaks": [], "matches": [], "line": None}
        return {"engine": engine, "matched": False, "track": None, "score": 0.0, "threshold": float(thr), "confidence": 0.0,
                "speed": None, "pitch_st": None, "offset_s": None, "latency_ms": 0.0, "candidates": [], "pitch_search": None, "debug": dbg}

    def _run_classic(self, x: np.ndarray, debug: bool) -> dict:
        t0 = time.perf_counter()
        r = self.classic.match(x, top_k=5, debug=debug)
        ms = (time.perf_counter() - t0) * 1000.0
        seconds = len(x) / SAMPLE_RATE
        thr = self.decision.at(seconds)["classic"]
        out = self._empty("classic", debug, seconds)
        out["latency_ms"] = round(ms, 1)
        out["score"] = float(r["score"])
        out["confidence"] = round(classic_engine.confidence(r["score"], thr), 3)
        out["candidates"] = self._candidates(r["candidates"])
        if r["candidates"]:
            out["track"] = self.tracks[r["candidates"][0][0]]
            out["matched"] = bool(r["score"] >= thr)
            if r["offset_frames"] is not None:
                out["offset_s"] = round(float(r["offset_frames"]) * classic_engine.SECONDS_PER_FRAME, 3)
        if debug:
            out["debug"] = {"n_peaks": r["n_peaks"], "n_hashes": r["n_hashes"], "n_hash_hits": r["n_hash_hits"], **r["debug"]}
        return out

    def peaknet_pass(self, x: np.ndarray, st: float = 0.0, *, emb: np.ndarray | None = None, exclude: int | None = None,
                     debug: bool = False) -> PeakNetPass:
        """Run the network and its search over ``x`` with a pitch shift of ``st`` semitones undone first.

        ``emb``: fingerprints already computed for exactly that version of the clip (the evaluation
        cuts them from one long excerpt). ``exclude``: a track to leave out of the database.
        """
        version = []

        def audio() -> np.ndarray:                      # made once, and only if somebody needs it
            if not version:
                version.append(undo_shift(x, st))
            return version[0]

        points = None
        if emb is None:
            points = peaks_from_audio(audio(), SEGMENT_HOP)
            emb = self.model.embed(points)
        seconds = hypothesis_length(len(x), st) / SAMPLE_RATE
        r = self.peaknet.match(emb, query_hop_s=SEGMENT_HOP / SAMPLE_RATE, top_k=5, debug=debug, exclude=exclude)
        runner_up = r["candidates"][1][1] if len(r["candidates"]) > 1 else 0.0
        return PeakNetPass(st, seconds, r, self.decision.peaknet_threshold(seconds, runner_up), audio, points)

    def residual_pitch(self, p: PeakNetPass, rough: bool = False) -> float | None:
        """What is left of the pitch shift in the version ``p`` saw, read against its best candidate (pitch.py).

        The estimate compares the clip with the stretch of the song it covers, which the fitted line
        gives. Reported values need the line the speed is reported from (clips of 5 s and more);
        ``rough`` also accepts the line of a shorter clip, which is enough to steer the search.
        """
        line = p.r["fit"] if rough else p.r["line"]
        if self.pitch is None or line is None or p.top is None:
            return None
        start = float(line["intercept_s"])
        return self.pitch.estimate(p.audio(), p.top, start, start + float(line["slope"]) * p.seconds)

    def peaknet_search(self, x: np.ndarray, plain: PeakNetPass, *, make_pass=None, exclude: int | None = None,
                       debug: bool = False) -> tuple[PeakNetPass, list[float]]:
        """The pitch search (pitch_search.py) for a clip the plain pass did not clearly find.

        Returns the best pass other than the plain one and the shifts that were tried.
        ``make_pass(st)`` lets the evaluation supply the passes for the fixed hypotheses.
        """
        run = make_pass or (lambda st: self.peaknet_pass(x, st, exclude=exclude, debug=debug))
        passes = [run(st) for st in self.search.hypotheses_st]
        tried = [float(st) for st in self.search.hypotheses_st]
        best = max(passes, key=lambda p: p.lead)
        # One refined pass: undo exactly the shift that the best pass so far (the plain one included) still shows.
        seed = max(plain, best, key=lambda p: p.lead)
        left = self.residual_pitch(seed, rough=True)
        if left is not None and REFINE_MIN_ST <= abs(left) <= REFINE_MAX_ST:
            refined = self.peaknet_pass(x, round(seed.st + left, 2), exclude=exclude, debug=debug)
            tried.append(refined.st)
            if refined.lead > best.lead:
                best = refined
        return best, tried

    def _run_peaknet(self, x: np.ndarray, debug: bool) -> dict:
        t0 = time.perf_counter()
        plain = self.peaknet_pass(x, debug=debug)
        chosen, threshold, tried = plain, plain.threshold, [0.0]
        search = self.search
        if search is not None and plain.lead < search.clear_lead and plain.seconds >= search.min_seconds:
            best, more = self.peaknet_search(x, plain, debug=debug)
            tried += more
            margin = self.decision.at(plain.seconds)["search_margin"]    # anything but the plain pass must clear this as well
            if best.lead - margin > plain.lead:
                chosen, threshold = best, best.threshold + margin
        ms = (time.perf_counter() - t0) * 1000.0

        r = chosen.r
        stretch = tempo_factor(chosen.st)                      # the chosen pass saw the clip this many times longer
        out = self._empty("peaknet", debug, len(x) / SAMPLE_RATE)
        out["threshold"] = round(threshold, 4)
        out["latency_ms"] = round(ms, 1)
        out["score"] = round(chosen.score, 4)
        out["confidence"] = round(peaknet_search.confidence(chosen.score, threshold), 3)
        out["candidates"] = self._candidates(r["candidates"])
        if search is not None:
            out["pitch_search"] = {
                "tried_st": [round(st, 2) for st in tried],
                "chosen_st": round(chosen.st, 2),
                "plain": {"track_id": None if plain.top is None else self.tracks[plain.top]["id"], "score": round(plain.score, 4),
                          "matched": plain.lead >= 0.0},
            }
        line = r["line"]
        if chosen.top is not None:
            out["track"] = self.tracks[chosen.top]
            out["matched"] = bool(chosen.score >= threshold)
            # the pass measured the tempo of the resampled clip; the upload is `stretch` times faster than that
            out["speed"] = None if r["speed"] is None else round(float(r["speed"]) * stretch, 3)
            out["offset_s"] = None if r["offset_s"] is None else round(float(r["offset_s"]), 3)
            left = self.residual_pitch(chosen)
            out["pitch_st"] = None if left is None else round(chosen.st + left, 2)   # what was undone + what is still left
        if debug:
            hop_s = SEGMENT_HOP / SAMPLE_RATE
            peaks, matches = peaks_for_plot(chosen.points, hop_s), r["debug"]["matches"]
            if stretch != 1.0:                                   # back onto the uploaded clip's own time and frequency axes
                peaks = [[round(t / stretch, 3), round(f * stretch, 1), a] for t, f, a in peaks]
                matches = [[round(tq / stretch, 3), ts, sim] for tq, ts, sim in matches]
            out["debug"] = {
                "n_segments": r["n_segments"],
                "n_peaks": NPEAKS,
                "peaks": peaks,
                "matches": matches,
                "line": None if line is None else {"slope": round(line["slope"] * stretch, 4), "intercept_s": round(line["intercept_s"], 3)},
            }
        return out


def summarize_run(resp: dict) -> dict:
    """The compact record kept in history (never any audio)."""

    def eng(e: dict) -> dict:
        t = e["track"] if e["matched"] else None
        return {
            "matched": e["matched"],
            "track_id": t["id"] if t else None,
            "title": t["title"] if t else None,
            "artist": t["artist"] if t else None,
            "score": e["score"],
            "speed": e["speed"],
            "pitch_st": e["pitch_st"],
            "latency_ms": e["latency_ms"],
        }

    return {
        "id": resp["id"],
        "created_at": resp["created_at"],
        "source": resp["clip"]["source"],
        "duration_s": resp["clip"]["duration_s"],
        "truth": resp["truth"],
        "classic": eng(resp["engines"]["classic"]),
        "peaknet": eng(resp["engines"]["peaknet"]),
    }
