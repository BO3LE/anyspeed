"""A stand-in for separation/worker.py with the same command line and the same JSON answer.

It needs no PyTorch: it "separates" by scaling its input (vocals 0.5, drums 0.2, bass 0.2, other 0.1),
so the stems add up to the mix. A file ``fake-mode.txt`` next to the weights marker picks a failure,
or ``instrumental``: a song with next to no vocal (vocals 0.01, drums 0.5, bass 0.3, other 0.19);
every call is appended to ``calls.log`` there, with the names of the environment variables it was given.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

GAINS = {"vocals": 0.5, "drums": 0.2, "bass": 0.2, "other": 0.1}

parser = argparse.ArgumentParser()
parser.add_argument("command")
parser.add_argument("--input")
parser.add_argument("--output-dir")
parser.add_argument("--models-dir", required=True)
parser.add_argument("--model", default="htdemucs")
parser.add_argument("--threads", type=int, default=4)
parser.add_argument("--device", default="cpu")
args = parser.parse_args()
models = Path(args.models_dir)
mode = (models / "fake-mode.txt").read_text().strip() if (models / "fake-mode.txt").is_file() else "ok"
with open(models / "calls.log", "a") as log:
    log.write(json.dumps({"command": args.command, "model": args.model, "threads": args.threads, "device": args.device,
                          "env": sorted(os.environ)}) + "\n")
if mode == "instrumental":
    GAINS = {"vocals": 0.01, "drums": 0.5, "bass": 0.3, "other": 0.19}
if mode == "fail":
    print(json.dumps({"ok": False, "error": "RuntimeError: the model fell over"}))
    sys.exit(1)
if mode == "crash":
    sys.exit(3)
if mode == "garbage":
    print("this is not JSON")
    sys.exit(0)
if mode == "hang":
    time.sleep(30)
samples, rate = sf.read(args.input, dtype="float32", always_2d=True)
out = Path(args.output_dir)
out.mkdir(parents=True, exist_ok=True)
for name, gain in GAINS.items():
    if mode == "missing-stem" and name == "bass":
        continue
    sf.write(str(out / f"{name}.wav"), (samples.mean(axis=1) * gain).astype(np.float32), rate, format="WAV", subtype="FLOAT")
print("a progress line that is not JSON")
print(json.dumps({"ok": True, "protocol": 1, "model": args.model, "sources": list(GAINS), "sample_rate": rate,
                  "seconds": len(samples) / rate, "elapsed_s": 0.01, "device": args.device, "threads": args.threads,
                  "torch": "fake", "demucs": "fake"}))
