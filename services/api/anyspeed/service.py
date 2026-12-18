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
                "speed": None, "pitch_st": None, "offset_s": None, "latency_ms": 0.0, "candidates": [], "debug": dbg}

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

    def _run_peaknet(self, x: np.ndarray, debug: bool) -> dict:
        t0 = time.perf_counter()
        points = peaks_from_audio(x, SEGMENT_HOP)
        emb = self.model.embed(points)
        hop_s = SEGMENT_HOP / SAMPLE_RATE
        r = self.peaknet.match(emb, query_hop_s=hop_s, top_k=5, debug=debug)
        ms = (time.perf_counter() - t0) * 1000.0
        seconds = len(x) / SAMPLE_RATE
        runner_up = r["candidates"][1][1] if len(r["candidates"]) > 1 else 0.0
        thr = self.decision.peaknet_threshold(seconds, runner_up)
        out = self._empty("peaknet", debug, seconds)
        out["threshold"] = round(thr, 4)
        out["latency_ms"] = round(ms, 1)
        out["score"] = round(float(r["score"]), 4)
        out["confidence"] = round(peaknet_search.confidence(r["score"], thr), 3)
        out["candidates"] = self._candidates(r["candidates"])
        if r["candidates"]:
            out["track"] = self.tracks[r["candidates"][0][0]]
            out["matched"] = bool(r["score"] >= thr)
            out["speed"] = None if r["speed"] is None else round(float(r["speed"]), 3)
            out["offset_s"] = None if r["offset_s"] is None else round(float(r["offset_s"]), 3)
            line = r["line"]
            if self.pitch is not None and line is not None:      # needs the fitted line: same >= 5 s rule as the speed
                t0 = float(line["intercept_s"])
                est = self.pitch.estimate(x, r["candidates"][0][0], t0, t0 + float(line["slope"]) * seconds)
                out["pitch_st"] = None if est is None else round(est, 2)
        if debug:
            line = r["line"]
            out["debug"] = {
                "n_segments": r["n_segments"],
                "n_peaks": NPEAKS,
                "peaks": peaks_for_plot(points, hop_s),
                "matches": r["debug"]["matches"],
                "line": None if line is None else {"slope": round(line["slope"], 4), "intercept_s": round(line["intercept_s"], 3)},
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
