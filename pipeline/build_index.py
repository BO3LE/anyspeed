#!/usr/bin/env python3
"""Fingerprint the library with both engines and write the two indexes.

    classic_index.npz   sorted (hash, track/time) records      - Classic engine
    peaknet_db.npz      one 128-d fingerprint per 0.5 s         - PeakNetFP engine
    peaknet.faiss       Faiss IVF-PQ index over those vectors   - PeakNetFP engine
    index_meta.json     counts, parameters, thresholds

    python pipeline/build_index.py --tracks services/api/data/tracks.json \
        --audio data/library/wav --out services/api/data
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import wave
from dataclasses import asdict

import numpy as np

from anyspeed import __version__
from anyspeed.classic import DEFAULT_CONFIG as CLASSIC_CFG
from anyspeed.classic import ClassicIndex, fingerprint
from anyspeed.peaknet import PeakNetFP, PeakNetIndex
from anyspeed.peaknet.frontend import peaks_from_audio
from anyspeed.peaknet.search import DEFAULT_CONFIG as PEAKNET_CFG


def load_wav(path: str) -> np.ndarray:
    with wave.open(path, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (8000, 1, 2):
            raise SystemExit(f"{path}: expected 8 kHz mono 16-bit PCM")
        pcm = w.readframes(w.getnframes())
    return (np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tracks", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--weights", default=None, help="default: <out>/peaknet_weights.npz")
    args = ap.parse_args()

    with open(args.tracks, encoding="utf-8") as fh:
        tracks = json.load(fh)
    model = PeakNetFP.load(args.weights or os.path.join(args.out, "peaknet_weights.npz"))

    t0 = time.time()
    clips = []
    embeddings = []
    seconds = 0.0
    for n, tr in enumerate(tracks, 1):
        x = load_wav(os.path.join(args.audio, f"{tr['id']}.wav"))
        seconds += len(x) / 8000.0
        clips.append(x)
        embeddings.append(model.embed(peaks_from_audio(x)))
        if n % 100 == 0 or n == len(tracks):
            print(f"  fingerprinted {n}/{len(tracks)} tracks  ({time.time() - t0:.0f} s)", flush=True)

    t1 = time.time()
    classic = ClassicIndex.build(clips, CLASSIC_CFG)
    classic.save(os.path.join(args.out, "classic_index.npz"))
    t_classic = time.time() - t1

    t1 = time.time()
    peaknet = PeakNetIndex.build(embeddings, PEAKNET_CFG)
    peaknet.save(os.path.join(args.out, "peaknet_db.npz"), os.path.join(args.out, "peaknet.faiss"))
    t_faiss = time.time() - t1

    n_peaks = sum(len(fingerprint(c, CLASSIC_CFG)[2]) for c in clips[:20]) / max(1, min(20, len(clips)))
    meta = {
        "engine_version": __version__,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tracks": len(tracks),
        "seconds_indexed": round(seconds, 1),
        "classic": {
            "hashes": len(classic),
            "hashes_per_second": round(len(classic) / max(seconds, 1e-9), 1),
            "peaks_per_track_sample_mean": round(n_peaks, 1),
            "config": asdict(CLASSIC_CFG),
        },
        "peaknet": {
            "segments": len(peaknet),
            "embedding_dim": int(peaknet.emb.shape[1]),
            "index": peaknet.index_kind,
            "model_params": model.n_params,
            "config": asdict(PEAKNET_CFG),
        },
        "thresholds": {"classic": CLASSIC_CFG.threshold, "peaknet": PEAKNET_CFG.threshold},
        "build_seconds": {"fingerprint": round(t1 - t0 - t_classic, 1), "classic_index": round(t_classic, 1), "faiss": round(t_faiss, 1)},
    }
    # keep thresholds that an earlier calibration run wrote
    meta_path = os.path.join(args.out, "index_meta.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path) as fh:
                old = json.load(fh)
            if old.get("thresholds", {}).get("calibrated"):
                meta["thresholds"] = old["thresholds"]
        except (OSError, ValueError):
            pass
    with open(meta_path, "w") as fh:
        json.dump(meta, fh, indent=1)

    for name in ("classic_index.npz", "peaknet_db.npz", "peaknet.faiss", "peaknet_weights.npz", "tracks.json"):
        p = os.path.join(args.out, name)
        if os.path.exists(p):
            print(f"  {os.path.getsize(p) / 1e6:7.2f} MB  {name}")
    print(json.dumps({k: meta[k] for k in ("tracks", "seconds_indexed")} | {"classic_hashes": len(classic), "peaknet_segments": len(peaknet), "faiss": peaknet.index_kind}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
