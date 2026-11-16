#!/usr/bin/env python3
"""Convert the authors' PeakNetFP TensorFlow checkpoint to a plain .npz.

The published checkpoint (https://doi.org/10.5281/zenodo.15782389, MIT) holds
21 weight tensors - one 1x1 convolution kernel per MLP layer, no biases, no
batch-norm - 169,296 numbers in total. This writes them under short names the
NumPy port understands:

    l1_s{scale}_m{layer}   set-abstraction layer 1, 3 scales x 3 MLP layers
    l2_s{scale}_m{layer}   set-abstraction layer 2
    l3_m{layer}            final global layer

Offline tool: needs TensorFlow only to read the checkpoint format.

    python pipeline/convert_weights.py CKPT_PREFIX OUT.npz
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import numpy as np
import tensorflow as tf

SUFFIX = "/pnet_conv/.ATTRIBUTES/VARIABLE_VALUE"


def convert(ckpt_prefix: str) -> dict[str, np.ndarray]:
    reader = tf.train.load_checkpoint(ckpt_prefix)
    out: dict[str, np.ndarray] = {}
    for layer in (1, 2):
        for scale in range(3):
            for m in range(3):
                out[f"l{layer}_s{scale}_m{m}"] = reader.get_tensor(f"model/layer{layer}/mlp_list/{scale}/{m}{SUFFIX}")
    for m in range(3):
        out[f"l3_m{m}"] = reader.get_tensor(f"model/layer3/mlp_list/{m}{SUFFIX}")
    return {k: v.astype(np.float32) for k, v in out.items()}


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    weights = convert(sys.argv[1])
    total = sum(v.size for v in weights.values())
    for name, w in weights.items():
        print(f"  {name:10s} {tuple(w.shape)}")
    print(f"{len(weights)} tensors, {total:,} parameters")
    if total != 169_296:
        print("unexpected parameter count - is this the PeakNetFP checkpoint?")
        return 1
    np.savez(sys.argv[2], **weights)
    print(f"wrote {sys.argv[2]} ({os.path.getsize(sys.argv[2]) / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
