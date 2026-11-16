#!/usr/bin/env python3
"""Parity test: NumPy PeakNetFP port vs. the authors' TensorFlow code.

Runs the *original* implementation (a clone of
https://github.com/guillemcortes/peaknetfp with the published checkpoint
restored) and our NumPy port on the same audio, and compares every stage:

  1. mel-spectrogram                (their kapre/TF layer   vs  anyspeed.peaknet.frontend)
  2. peak point clouds              (their get_peaks_from_mel vs extract_peaks)
  3. network, same input            (their PointNetAFP      vs  PeakNetFP.embed on *their* peaks)
  4. end to end                     (audio -> fingerprint, both pipelines)

Offline tool - this is the only place TensorFlow is used.

    python pipeline/parity_test.py --upstream data/upstream/peaknetfp \
        --ckpt data/raw/peaknetfp_checkpoints/peaknetfp_checkpoints/peaknetfp/ckpt-100 \
        --weights services/api/data/peaknet_weights.npz \
        --audio-dir data/library/wav --n-files 40 --report docs/parity_report.json
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
import wave

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import numpy as np


def load_wav_8k(path: str) -> np.ndarray:
    with wave.open(path, "rb") as w:
        if w.getframerate() != 8000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError(f"{path}: expected 8 kHz mono 16-bit")
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float64) / 2**15   # exactly as the authors' load_audio


def synthetic_clips(n: int, seconds: float = 6.0, seed: int = 7) -> list[np.ndarray]:
    """Deterministic music-like test signals (used when no audio folder is given)."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * 8000)) / 8000.0
    clips = []
    for _ in range(n):
        x = 0.02 * rng.standard_normal(len(t))
        for _ in range(rng.integers(4, 9)):                      # a few notes with harmonics and decay
            f0 = rng.uniform(150, 1200)
            start = rng.uniform(0, seconds - 0.5)
            env = np.where(t >= start, np.exp(-(t - start) * rng.uniform(1.5, 6.0)), 0.0)
            for h in range(1, 5):
                x += rng.uniform(0.05, 0.3) / h * env * np.sin(2 * np.pi * f0 * h * t + rng.uniform(0, 6.28))
        x = np.clip(x / (np.max(np.abs(x)) + 1e-9) * rng.uniform(0.2, 0.95), -1, 1)
        clips.append(np.round(x * 32767) / 2**15)                # quantise like 16-bit audio
    return clips


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream", required=True, help="clone of the authors' repository")
    ap.add_argument("--ckpt", required=True, help="checkpoint prefix, e.g. .../peaknetfp/ckpt-100")
    ap.add_argument("--weights", required=True, help="converted .npz used by the port")
    ap.add_argument("--audio-dir", default=None, help="folder of 8 kHz mono wav files (searched recursively)")
    ap.add_argument("--n-files", type=int, default=40)
    ap.add_argument("--report", default=None, help="write a JSON report here")
    args = ap.parse_args()

    # ---- the authors' implementation -------------------------------------------------
    sys.path.insert(0, os.path.abspath(args.upstream))
    import tensorflow as tf
    import yaml
    from model.fp.melspec.melspectrogram import get_melspec_layer
    from model.fp.nnfp import get_fingerprinter
    from model.trainer import get_peaks_from_mel

    with open(os.path.join(args.upstream, "config", "peaknetfp.yaml")) as fh:
        cfg = yaml.safe_load(fh)
    melspec_layer = get_melspec_layer(cfg, trainable=False)
    fingerprinter = get_fingerprinter(cfg, trainable=False)
    status = tf.train.Checkpoint(model=fingerprinter).restore(args.ckpt)
    status.expect_partial()

    # ---- our port ----------------------------------------------------------------------
    from anyspeed.peaknet import PeakNetFP, extract_peaks, melspectrogram, segment_audio

    port = PeakNetFP.load(args.weights)

    # ---- audio -------------------------------------------------------------------------
    if args.audio_dir:
        files = sorted(glob.glob(os.path.join(args.audio_dir, "**", "*.wav"), recursive=True))
        if not files:
            print(f"no wav files under {args.audio_dir}")
            return 2
        pick = np.linspace(0, len(files) - 1, min(args.n_files, len(files))).astype(int)
        clips = [load_wav_8k(files[i]) for i in pick]
        source = f"{len(clips)} files from {os.path.basename(os.path.normpath(args.audio_dir))}"
    else:
        clips = synthetic_clips(args.n_files)
        source = f"{len(clips)} synthetic clips"

    segments = np.concatenate([segment_audio(c.astype(np.float32)) for c in clips], axis=0)     # (N, 8000)
    n = len(segments)
    print(f"audio: {source} -> {n} one-second segments")

    # ---- run both ----------------------------------------------------------------------
    ref_mel, ref_peaks, ref_emb = [], [], []
    t0 = time.time()
    for s in range(0, n, 125):                                   # the authors' TS_BATCH_SZ
        x = tf.constant(segments[s : s + 125][:, None, :], dtype=tf.float32)     # (B, 1, 8000)
        mel = melspec_layer(x)                                   # (B, 256, 32, 1)
        peaks = get_peaks_from_mel(melspec=mel, cfg=cfg)         # (B, 256, 3)
        emb = fingerprinter(peaks)                               # (B, 128)
        ref_mel.append(mel.numpy()[..., 0])
        ref_peaks.append(peaks.numpy())
        ref_emb.append(emb.numpy())
    t_ref = time.time() - t0
    ref_mel, ref_peaks, ref_emb = (np.concatenate(a, axis=0) for a in (ref_mel, ref_peaks, ref_emb))

    t0 = time.time()
    our_mel = melspectrogram(segments)
    our_peaks = extract_peaks(our_mel)
    our_emb = port.embed(our_peaks)
    t_port = time.time() - t0
    net_only = port.embed(ref_peaks)                             # our network on *their* peaks

    # ---- compare -----------------------------------------------------------------------
    def cos(a, b):
        return np.sum(a * b, axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-12)

    mel_err = np.abs(our_mel - ref_mel)
    peaks_equal = np.all(np.isclose(our_peaks, ref_peaks, atol=1e-6), axis=(1, 2))
    # order-insensitive check: same set of (freq, time) cells among the 256 points
    def cell_set(p):
        return {(int(round(f * 255)), int(round(t * 31))) for f, t in p[:, :2]}

    jaccard = np.array([len(cell_set(a) & cell_set(b)) / max(1, len(cell_set(a) | cell_set(b))) for a, b in zip(our_peaks, ref_peaks)])
    cos_net = cos(net_only, ref_emb)
    cos_e2e = cos(our_emb, ref_emb)

    report = {
        "audio": source,
        "segments": int(n),
        "port_parameters": port.n_params,
        "melspectrogram": {"max_abs_error": float(mel_err.max()), "mean_abs_error": float(mel_err.mean())},
        "peaks": {
            "segments_identical": int(peaks_equal.sum()),
            "segments_identical_pct": float(100.0 * peaks_equal.mean()),
            "mean_peak_set_overlap": float(jaccard.mean()),
            "min_peak_set_overlap": float(jaccard.min()),
        },
        "network_same_input": {
            "max_abs_error": float(np.abs(net_only - ref_emb).max()),
            "min_cosine": float(cos_net.min()),
            "mean_cosine": float(cos_net.mean()),
        },
        "end_to_end": {
            "min_cosine": float(cos_e2e.min()),
            "mean_cosine": float(cos_e2e.mean()),
            "median_cosine": float(np.median(cos_e2e)),
            "pct_above_0.999": float(100.0 * np.mean(cos_e2e > 0.999)),
            "pct_above_0.99": float(100.0 * np.mean(cos_e2e > 0.99)),
            "segments_below_0.999": int(np.sum(cos_e2e <= 0.999)),
            "max_abs_error": float(np.abs(our_emb - ref_emb).max()),
        },
        "seconds": {"tensorflow_reference": round(t_ref, 2), "numpy_port": round(t_port, 2)},
        "versions": {"tensorflow": tf.__version__, "numpy": np.__version__},
    }
    print(json.dumps(report, indent=2))

    # Pass criteria. The two implementations use different FFT and BLAS libraries, so a handful of
    # segments differ by float rounding (a near-tie between two peaks, or a neighbour sitting exactly
    # on a ball-query radius). The test therefore asks for agreement in aggregate, plus a floor on the
    # worst segment, rather than bit-exactness.
    e2e, net = report["end_to_end"], report["network_same_input"]
    report["criteria"] = {
        "network_mean_cosine_min": 0.99999,
        "end_to_end_mean_cosine_min": 0.9999,
        "end_to_end_pct_above_0.999_min": 99.9,
        "end_to_end_worst_segment_cosine_min": 0.99,
    }
    ok = (net["mean_cosine"] > 0.99999 and e2e["mean_cosine"] > 0.9999
          and e2e["pct_above_0.999"] >= 99.9 and e2e["min_cosine"] > 0.99)
    report["pass"] = bool(ok)
    if args.report:
        with open(args.report, "w") as fh:
            json.dump(report, fh, indent=2)
        print(f"wrote {args.report}")
    print("PARITY", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
