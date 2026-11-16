#!/usr/bin/env python3
"""How do the engines cope with a microphone-like signal path?

The paper evaluates time-stretching only, and the published PeakNetFP weights
were trained without noise or room augmentation (TR_BG_AUG / TR_IR_AUG are off
in the authors' config). The app's Identify page, however, listens through a
microphone. This script measures both engines on 10 s clips under simulated
playback-and-record conditions, at normal speed and sped up:

  clean         the clip as is
  noise N dB    white noise added at the given signal-to-noise ratio
  room          a small-room echo (exponentially decaying impulse response, RT60 ~0.3 s)
  speaker       band-limited like a small loudspeaker (roughly 400-3400 Hz)
  mic           speaker + room + noise at 15 dB  (a plausible phone-to-laptop path)

    python pipeline/robustness_check.py --data services/api/data --audio data/library/wav --out docs/robustness.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

FS = 8000


def add_noise(x, snr_db, rng):
    p = np.mean(x**2) + 1e-12
    n = rng.standard_normal(len(x)).astype(np.float32)
    return x + n * np.sqrt(p / (10 ** (snr_db / 10)))


def room(x, rng, rt60=0.3):
    n = int(rt60 * FS)
    ir = rng.standard_normal(n) * np.exp(-6.9 * np.arange(n) / n)
    ir[0] = 4.0                                   # direct sound dominates
    y = np.convolve(x, ir / np.sqrt(np.sum(ir**2)))[: len(x)]
    return y.astype(np.float32)


def speaker(x, lo=400.0, hi=3400.0):
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / FS)
    gain = 1.0 / np.sqrt(1 + (lo / np.maximum(f, 1e-6)) ** 6) / np.sqrt(1 + (f / hi) ** 6)
    return np.fft.irfft(spec * gain, len(x)).astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--rows", default=None, help="save raw PeakNetFP scores per condition (.npz) for threshold analysis")
    ap.add_argument("--tracks", type=int, default=100)
    ap.add_argument("--speeds", default="1.0,1.2,1.5")
    ap.add_argument("--sox", default=os.path.join(os.path.dirname(sys.executable), "sox"))
    args = ap.parse_args()

    from anyspeed.service import Recognizer

    rec = Recognizer(args.data)
    rng = np.random.default_rng(11)
    speeds = [float(s) for s in args.speeds.split(",")]
    conditions = {
        "clean": lambda x: x,
        "noise 20 dB": lambda x: add_noise(x, 20, rng),
        "noise 10 dB": lambda x: add_noise(x, 10, rng),
        "noise 5 dB": lambda x: add_noise(x, 5, rng),
        "noise 0 dB": lambda x: add_noise(x, 0, rng),
        "room": lambda x: room(x, rng),
        "speaker": speaker,
        "mic (speaker + room + noise 15 dB)": lambda x: add_noise(room(speaker(x), rng), 15, rng),
    }
    from anyspeed.peaknet.frontend import peaks_from_audio

    picks = np.linspace(0, len(rec.tracks) - 1, args.tracks).astype(int)
    th = rec.decision.at(10.0)
    cthr = th["classic"]
    needed = lambda runner_up: rec.decision.peaknet_threshold(10.0, runner_up)
    # per (speed, condition): counts of [top-1 right, identified, unknown song accepted], and raw PeakNetFP scores
    stats = {s: {c: {"classic": [0, 0, 0], "peaknet": [0, 0, 0], "rows": []} for c in conditions} for s in speeds}
    for k, ti in enumerate(picks, 1):
        ti = int(ti)
        tid = rec.tracks[ti]["id"]
        path = os.path.join(args.audio, f"{tid}.wav")
        for s in speeds:
            cmd = [args.sox, "-V1", path, "-t", "raw", "-e", "signed-integer", "-b", "16", "-c", "1", "-r", str(FS), "-"]
            if s != 1.0:
                cmd += ["tempo", f"{s:g}"]
            y = np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, dtype=np.int16).astype(np.float32) / 32768.0
            start = int(rng.integers(0, len(y) - 10 * FS + 1))
            clip = y[start : start + 10 * FS]
            for cname, fn in conditions.items():
                x = fn(clip).astype(np.float32)
                d = stats[s][cname]
                # Classic
                c = rec.classic.match(x, top_k=5)["candidates"]
                right = bool(c) and c[0][0] == ti
                wrong = [v for t, v in c if t != ti]
                d["classic"][0] += int(right)
                d["classic"][1] += int(right and c[0][1] >= cthr)
                d["classic"][2] += int(bool(wrong) and wrong[0] >= cthr)           # same clip, its own track hidden
                # PeakNetFP
                emb = rec.model.embed(peaks_from_audio(x))
                p = rec.peaknet.match(emb, top_k=5)["candidates"]
                right = bool(p) and p[0][0] == ti
                score = p[0][1] if p else 0.0
                second = p[1][1] if len(p) > 1 else 0.0
                u = rec.peaknet.match(emb, top_k=5, exclude=ti)["candidates"]       # the song is not in the library
                w1 = u[0][1] if u else 0.0
                w2 = u[1][1] if len(u) > 1 else 0.0
                d["peaknet"][0] += int(right)
                d["peaknet"][1] += int(right and score >= needed(second))
                d["peaknet"][2] += int(w1 >= needed(w2))
                d["rows"].append([float(right), score, second, w1, w2])
        if k % 25 == 0:
            print(f"  {k}/{len(picks)}", flush=True)

    n = len(picks)
    out = {
        "tracks": n, "clip_s": 10,
        "decision": {"classic_threshold": cthr, "peaknet": {"threshold": th["peaknet"], "margin": th["peaknet_margin"], "floor": th["peaknet_floor"]}},
        "note": "Simulated signal paths, not real recordings. 'unknown' = the same clip with its own track hidden from the index, i.e. a song that is not in the library; ideally 0.",
        "speeds": {},
    }
    raw = {}
    for s in speeds:
        print(f"\nspeed {s:g}x  ({n} clips of 10 s)         classic top1 / found / unknown     peaknet top1 / found / unknown    peaknet median score")
        out["speeds"][f"{s:g}"] = {}
        for cname, d in stats[s].items():
            c, p = d["classic"], d["peaknet"]
            rows = np.asarray(d["rows"])
            med = float(np.median(rows[:, 1]))
            raw[f"{s:g}|{cname}"] = rows
            print(f"  {cname:36s}  {100*c[0]/n:4.0f}% / {100*c[1]/n:3.0f}% / {100*c[2]/n:4.1f}%          {100*p[0]/n:4.0f}% / {100*p[1]/n:3.0f}% / {100*p[2]/n:4.1f}%          {med:.2f}")
            out["speeds"][f"{s:g}"][cname] = {
                "classic_top1": c[0] / n, "classic_found": c[1] / n, "classic_unknown_accept": c[2] / n,
                "peaknet_top1": p[0] / n, "peaknet_found": p[1] / n, "peaknet_unknown_accept": p[2] / n,
                "peaknet_median_score": round(med, 3),
            }
    if args.out:
        with open(args.out, "w") as fh:
            json.dump(out, fh, indent=1)
        print(f"\nwrote {args.out}")
    if args.rows:
        np.savez_compressed(args.rows, **raw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
