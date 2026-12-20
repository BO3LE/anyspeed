"""Mesh helpers for the persona avatars. Pure NumPy, no Blender: the same code can be tested outside it.

Model space is the one glTF uses: metres, +Y up, +Z towards the viewer, so the character's left is +X.
A ``Part`` is one piece of a character: vertices, faces, a material per face, optional shape keys
(the same vertices in another pose) and bone weights.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

BONES = ("Chest", "Neck", "Head")


def smoothstep(e0: float, e1: float, x):
    t = np.clip((np.asarray(x, dtype=np.float64) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def normalize(v: np.ndarray) -> np.ndarray:
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def direction(az_deg, el_deg) -> np.ndarray:
    """Unit vector for an azimuth (0 = front, +90 = the character's left) and an elevation, in degrees."""
    az, el = np.radians(az_deg), np.radians(el_deg)
    return np.stack([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)], axis=-1)


def rotate_x(points: np.ndarray, pivot: np.ndarray, angle) -> np.ndarray:
    """Rotate about the X axis through ``pivot``; a positive angle moves points in front of it downwards."""
    p = points - pivot
    c, s = np.cos(angle), np.sin(angle)
    out = np.stack([p[..., 0], p[..., 1] * c - p[..., 2] * s, p[..., 1] * s + p[..., 2] * c], axis=-1)
    return out + pivot


def rotation(rx_deg: float = 0.0, ry_deg: float = 0.0, rz_deg: float = 0.0) -> np.ndarray:
    """Rotation matrix: about X, then Y, then Z (degrees)."""
    rx, ry, rz = np.radians([rx_deg, ry_deg, rz_deg])
    mx = np.array([[1, 0, 0], [0, np.cos(rx), -np.sin(rx)], [0, np.sin(rx), np.cos(rx)]])
    my = np.array([[np.cos(ry), 0, np.sin(ry)], [0, 1, 0], [-np.sin(ry), 0, np.cos(ry)]])
    mz = np.array([[np.cos(rz), -np.sin(rz), 0], [np.sin(rz), np.cos(rz), 0], [0, 0, 1]])
    return mz @ my @ mx


@dataclass
class Part:
    name: str
    verts: np.ndarray                                   # (N, 3)
    faces: np.ndarray                                   # (M, 4) quads or (M, 3) triangles, as vertex indices
    material: str | list[str] = "skin"                  # one name, or one per face
    keys: dict[str, np.ndarray] = field(default_factory=dict)     # shape key -> (N, 3) positions
    weights: dict[str, np.ndarray] = field(default_factory=dict)  # bone -> (N,) weight; empty means all on Head
    two_sided: bool = False

    def __post_init__(self) -> None:
        self.verts = np.asarray(self.verts, dtype=np.float64).reshape(-1, 3)
        self.faces = np.asarray(self.faces, dtype=np.int64)
        if not np.all(np.isfinite(self.verts)):
            raise ValueError(f"{self.name}: a vertex is not finite")
        if len(self.faces) and (self.faces.min() < 0 or self.faces.max() >= len(self.verts)):
            raise ValueError(f"{self.name}: a face points outside the vertex list")
        for key, pos in self.keys.items():
            if pos.shape != self.verts.shape or not np.all(np.isfinite(pos)):
                raise ValueError(f"{self.name}: shape key {key} does not fit the mesh")

    def materials(self) -> list[str]:
        return [self.material] * len(self.faces) if isinstance(self.material, str) else list(self.material)

    def moved(self, offset) -> "Part":
        off = np.asarray(offset, dtype=np.float64)
        return Part(self.name, self.verts + off, self.faces, self.material, {k: v + off for k, v in self.keys.items()},
                    dict(self.weights), self.two_sided)


def grid_faces(rows: int, cols: int, *, wrap: bool = True, first: int = 0) -> np.ndarray:
    """Quads of a (rows x cols) vertex grid stored row by row. ``wrap`` joins the last column to the first."""
    r = np.arange(rows - 1)[:, None]
    c = np.arange(cols if wrap else cols - 1)[None, :]
    c1 = (c + 1) % cols
    a, b = first + r * cols + c, first + r * cols + c1
    return np.stack([a, b, b + cols, a + cols], axis=-1).reshape(-1, 4)


def fan(centre: int, ring: np.ndarray) -> np.ndarray:
    """Triangles from a centre vertex to a closed ring of vertex indices, written as degenerate quads."""
    nxt = np.roll(ring, -1)
    return np.stack([np.full_like(ring, centre), ring, nxt, nxt], axis=-1)


def face_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    d = verts[faces[:, -1]]
    return np.cross(c - a, d - b) if faces.shape[1] == 4 else np.cross(b - a, c - a)


def orient(verts: np.ndarray, faces: np.ndarray, *, outward_from=None, axis_y: bool = False) -> np.ndarray:
    """Flip the winding of all faces if most of them face inwards.

    Outwards is away from the point ``outward_from`` or, with ``axis_y``, away from the vertical line
    through it (for cloth and bodies, which are tubes rather than balls).
    """
    if len(faces) == 0:
        return faces
    n = face_normals(verts, faces)
    centre = verts[faces].mean(axis=1)
    ref = centre - (np.zeros(3) if outward_from is None else np.asarray(outward_from, dtype=np.float64))
    if axis_y:
        ref[:, 1] = 0.0
    return faces[:, ::-1].copy() if np.sum(np.einsum("ij,ij->i", n, ref)) < 0 else faces


def vertex_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    n = face_normals(verts, faces)
    out = np.zeros_like(verts)
    for k in range(faces.shape[1]):
        np.add.at(out, faces[:, k], n)
    return normalize(out)


def ellipsoid(name: str, centre, radii, *, rows: int = 12, cols: int = 20, material: str = "skin", rot: np.ndarray | None = None) -> Part:
    """A closed ellipsoid: poles on its local Y axis."""
    lat = np.linspace(-np.pi / 2, np.pi / 2, rows + 1)[1:-1]
    lon = np.linspace(0, 2 * np.pi, cols, endpoint=False)
    ring = np.stack([np.cos(lat)[:, None] * np.sin(lon)[None, :], np.repeat(np.sin(lat)[:, None], cols, axis=1),
                     np.cos(lat)[:, None] * np.cos(lon)[None, :]], axis=-1).reshape(-1, 3)
    local = np.concatenate([ring, [[0, -1, 0]], [[0, 1, 0]]]) * np.asarray(radii, dtype=np.float64)
    if rot is not None:
        local = local @ rot.T
    verts = local + np.asarray(centre, dtype=np.float64)
    n = len(ring)
    faces = np.concatenate([grid_faces(rows - 1, cols), fan(n, np.arange(cols))[:, ::-1], fan(n + 1, np.arange(n - cols, n))])
    return Part(name, verts, orient(verts, faces, outward_from=centre), material)


def tube(name: str, path: np.ndarray, radius, *, closed: bool = False, sides: int = 10, material: str = "cloth",
         flatten: float = 1.0, up=(0.0, 1.0, 0.0), cap: bool = True) -> Part:
    """A tube swept along ``path`` (K, 3). ``radius`` is a number or one per point; ``flatten`` squashes it along ``up``."""
    path = np.asarray(path, dtype=np.float64)
    k = len(path)
    rad = np.broadcast_to(np.asarray(radius, dtype=np.float64), (k,))
    tangent = normalize(np.roll(path, -1, axis=0) - np.roll(path, 1, axis=0)) if closed else normalize(np.gradient(path, axis=0))
    upv = np.broadcast_to(np.asarray(up, dtype=np.float64), (k, 3))
    side = normalize(np.cross(tangent, upv))
    lift = normalize(np.cross(side, tangent))
    ang = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    ring = (np.cos(ang)[None, :, None] * side[:, None, :] + flatten * np.sin(ang)[None, :, None] * lift[:, None, :]) * rad[:, None, None]
    verts = (path[:, None, :] + ring).reshape(-1, 3)
    faces = grid_faces(k, sides)
    if closed:
        last = (k - 1) * sides + np.arange(sides)
        nxt = np.roll(np.arange(sides), -1)
        faces = np.concatenate([faces, np.stack([last, (k - 1) * sides + nxt, nxt, np.arange(sides)], axis=-1)])
    elif cap:
        verts = np.concatenate([verts, path[:1], path[-1:]])
        faces = np.concatenate([faces, fan(k * sides, np.arange(sides))[:, ::-1], fan(k * sides + 1, (k - 1) * sides + np.arange(sides))])
    # A tube is oriented against its own centre line, not against a single point.
    n = face_normals(verts, faces)
    centre = verts[faces].mean(axis=1)
    nearest = path[np.argmin(np.linalg.norm(centre[:, None, :] - path[None, :, :], axis=-1), axis=1)]
    if np.sum(np.einsum("ij,ij->i", n, centre - nearest)) < 0:
        faces = faces[:, ::-1].copy()
    return Part(name, verts, faces, material)


def merge(name: str, parts: list[Part], key_names: tuple[str, ...] = ()) -> Part:
    """Join parts into one mesh. Every part gets every shape key (its own pose where it has none)."""
    verts, faces, mats = [], [], []
    keys: dict[str, list[np.ndarray]] = {k: [] for k in key_names}
    weights: dict[str, list[np.ndarray]] = {b: [] for b in BONES}
    offset = 0
    for p in parts:
        verts.append(p.verts)
        f = p.faces if p.faces.shape[1] == 4 else np.concatenate([p.faces, p.faces[:, -1:]], axis=1)
        faces.append(f + offset)
        mats.extend(p.materials())
        for k in key_names:
            keys[k].append(p.keys.get(k, p.verts))
        for b in BONES:
            default = 1.0 if (b == "Head" and not p.weights) else 0.0
            weights[b].append(np.asarray(p.weights.get(b, np.full(len(p.verts), default)), dtype=np.float64))
        offset += len(p.verts)
    return Part(name, np.concatenate(verts), np.concatenate(faces), mats, {k: np.concatenate(v) for k, v in keys.items()},
                {b: np.concatenate(v) for b, v in weights.items()}, any(p.two_sided for p in parts))
