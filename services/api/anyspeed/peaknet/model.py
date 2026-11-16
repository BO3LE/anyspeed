"""PeakNetFP network - NumPy forward pass.

Adapted from the PeakNetFP authors' code (CC BY-NC-SA 4.0):
``model/fp/nnfp.py`` (``PointNetAFP``) and ``model/fp/pnet2_layers/``.

Architecture (their ``config/peaknetfp.yaml``; Table 1 of the paper):

    input    256 peaks x (freq, time, amplitude), strongest first
    layer 1  set abstraction, multi-scale grouping: 200 anchors
             radius 0.1 / 0.2 / 0.3, up to 4 / 8 / 16 neighbours,
             MLP [16,16,32] / [32,32,64] / [32,48,64]      -> 160 features
    layer 2  same idea: 100 anchors, radius 0.2 / 0.3 / 0.4,
             MLP [32,32,64] / [64,64,128] / [64,64,128]    -> 320 features
    layer 3  group everything, MLP [128,256,128], max-pool -> 128-d
    output   L2-normalised 128-d fingerprint

"Anchors" are simply the first N points (sampling = 'topn'): since points are
sorted by amplitude these are the N strongest peaks. Each MLP layer is a 1x1
convolution without bias followed by ReLU; there is no batch normalisation.
169,296 weights in total.
"""

from __future__ import annotations

import numpy as np

LAYER1 = {"npoint": 200, "radius": (0.1, 0.2, 0.3), "nsample": (4, 8, 16)}
LAYER2 = {"npoint": 100, "radius": (0.2, 0.3, 0.4), "nsample": (4, 8, 16)}
EMB_DIM = 128


def _query_ball(radius: float, nsample: int, xyz: np.ndarray, centers: np.ndarray) -> np.ndarray:
    """Indices of up to ``nsample`` points within ``radius`` of each centre.

    Port of ``pyquery_ball_point``: of the points inside the ball it keeps the
    ``nsample`` with the lowest index (= the strongest peaks), and pads with
    the first one when there are fewer. Returns (B, S, nsample) int.
    """
    n = xyz.shape[1]
    # squared distances, same expansion as the reference: -2ab + a^2 + b^2
    d = np.float32(-2.0) * (centers @ xyz.transpose(0, 2, 1))
    d += np.sum(centers * centers, axis=-1)[:, :, None]
    d += np.sum(xyz * xyz, axis=-1)[:, None, :]
    idx = np.where(d > np.float32(radius**2), n, np.arange(n, dtype=np.int32)[None, None, :])
    idx = np.sort(np.partition(idx, nsample - 1, axis=-1)[:, :, :nsample], axis=-1)
    first = idx[:, :, :1]
    return np.where(idx == n, first, idx)


def _group(points: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """Gather (B, N, C) by (B, S, K) indices -> (B, S, K, C)."""
    return points[np.arange(points.shape[0])[:, None, None], idx]


def _mlp(x: np.ndarray, weights: list[np.ndarray]) -> np.ndarray:
    """Shared MLP (1x1 convolutions + ReLU) applied to the last axis."""
    lead = x.shape[:-1]
    x = x.reshape(-1, x.shape[-1])          # one big matrix product per layer instead of many tiny ones
    for w in weights:
        x = x @ w
        np.maximum(x, np.float32(0.0), out=x)
    return x.reshape(*lead, x.shape[-1])


class PeakNetFP:
    """The fingerprinter: (B, 256, 3) peak clouds -> (B, 128) unit vectors."""

    def __init__(self, weights: dict[str, np.ndarray]):
        def get(name: str) -> np.ndarray:
            w = np.asarray(weights[name], dtype=np.float32)
            return np.ascontiguousarray(w.reshape(w.shape[-2], w.shape[-1]))   # (1,1,Cin,Cout) -> (Cin,Cout)

        self.l1 = [[get(f"l1_s{s}_m{m}") for m in range(3)] for s in range(3)]
        self.l2 = [[get(f"l2_s{s}_m{m}") for m in range(3)] for s in range(3)]
        self.l3 = [get(f"l3_m{m}") for m in range(3)]
        self.n_params = int(sum(w.size for group in (*self.l1, *self.l2, self.l3) for w in group))

    @classmethod
    def load(cls, path: str) -> "PeakNetFP":
        with np.load(path) as z:
            return cls({k: z[k] for k in z.files})

    def _msg_layer(self, xyz, feats, cfg, weights):
        centers = xyz[:, : cfg["npoint"], :]
        outs = []
        for radius, nsample, mlp in zip(cfg["radius"], cfg["nsample"], weights):
            idx = _query_ball(radius, nsample, xyz, centers)
            local = (_group(xyz, idx) - centers[:, :, None, :]) / np.float32(radius)   # neighbourhood in local coordinates
            grouped = local if feats is None else np.concatenate([_group(feats, idx), local], axis=-1)
            outs.append(_mlp(grouped, mlp).max(axis=2))                                 # max-pool over the neighbourhood
        return centers, np.concatenate(outs, axis=-1)

    def embed(self, points: np.ndarray, batch: int = 64) -> np.ndarray:
        points = np.asarray(points, dtype=np.float32)
        out = np.zeros((len(points), EMB_DIM), dtype=np.float32)
        for s in range(0, len(points), batch):
            xyz = points[s : s + batch]
            xyz1, f1 = self._msg_layer(xyz, None, LAYER1, self.l1)
            xyz2, f2 = self._msg_layer(xyz1, f1, LAYER2, self.l2)
            g = _mlp(np.concatenate([xyz2, f2], axis=-1), self.l3).max(axis=1)         # global feature
            norm = np.sqrt(np.maximum(np.sum(g * g, axis=1, keepdims=True), np.float32(1e-12)))
            out[s : s + batch] = g / norm
        return out
