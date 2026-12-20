"""The bust: shoulders and chest as one draped volume, the neck, and the clothes that sit on them.

Model space: the origin is the base of the neck, between the shoulders; +Y up, +Z towards the viewer.
The bust is framed from the chest up, so the body is a single smooth form (the arms are inside the
garment's silhouette), and clothing is either the form itself in a cloth colour or a shell around it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import Part, ellipsoid, grid_faces, orient, smoothstep, tube


def catmull(xs: np.ndarray, ys: np.ndarray, x: np.ndarray) -> np.ndarray:
    """A smooth curve through the points (Catmull-Rom); ``xs`` must rise."""
    xs, ys, x = np.asarray(xs, float), np.asarray(ys, float), np.asarray(x, float)
    i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
    x0, x1 = xs[i], xs[i + 1]
    t = np.clip((x - x0) / (x1 - x0), 0, 1)
    slope = np.gradient(ys, xs)
    h = x1 - x0
    return ((2 * t**3 - 3 * t**2 + 1) * ys[i] + (t**3 - 2 * t**2 + t) * h * slope[i]
            + (-2 * t**3 + 3 * t**2) * ys[i + 1] + (t**3 - t**2) * h * slope[i + 1])


@dataclass
class BodySpec:
    """Cross-sections of the bust from the hem up: (height, half width, half depth, centre z), metres."""

    profile: tuple[tuple[float, float, float, float], ...] = (
        (-0.44, 0.165, 0.100, 0.000),
        (-0.32, 0.170, 0.105, 0.000),
        (-0.20, 0.180, 0.108, -0.002),
        (-0.10, 0.190, 0.103, -0.006),
        (-0.035, 0.190, 0.090, -0.011),
        (-0.004, 0.162, 0.079, -0.014),
        (0.014, 0.112, 0.067, -0.016),
        (0.032, 0.062, 0.054, -0.015),
        (0.052, 0.044, 0.043, -0.011),
    )
    power: float = 2.5              # 2 is an ellipse, more is boxier
    neck_r: float = 0.047
    neck_top: tuple[float, float, float] = (0.0, 0.128, -0.002)


class Body:
    def __init__(self, spec: BodySpec):
        self.spec = spec
        prof = np.array(spec.profile)
        self._y, self._w, self._d, self._cz = prof[:, 0], prof[:, 1], prof[:, 2], prof[:, 3]
        self.y_min, self.y_max = float(self._y[0]), float(self._y[-1])

    def section(self, y) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        yc = np.clip(y, self.y_min, self.y_max)
        return catmull(self._y, self._w, yc), catmull(self._y, self._d, yc), catmull(self._y, self._cz, yc)

    def radius(self, az_rad, y) -> np.ndarray:
        """Distance of the surface from the body's axis at a height, towards an azimuth (0 = front, radians)."""
        w, d, _ = self.section(y)
        n = self.spec.power
        return (np.abs(np.sin(az_rad) / w) ** n + np.abs(np.cos(az_rad) / d) ** n) ** (-1.0 / n)

    def point(self, az_rad, y, offset=0.0) -> np.ndarray:
        r = self.radius(az_rad, y) + offset
        _, _, cz = self.section(y)
        return np.stack([r * np.sin(az_rad), np.broadcast_to(y, np.shape(r)).astype(float), cz + r * np.cos(az_rad)], axis=-1)

    def heights(self, y_top: float | None = None, y_bottom: float | None = None, n: int = 30) -> np.ndarray:
        """Row heights from the top down, closer together where the shoulders turn."""
        top = self.y_max if y_top is None else y_top
        bottom = self.y_min if y_bottom is None else y_bottom
        t = np.linspace(0, 1, n)
        return top + (bottom - top) * t**1.6

    def torso(self, material: str = "cloth", *, cols: int = 72, paint=None) -> Part:
        """The bust itself. ``paint(az_deg, y) -> material name`` recolours faces (a yoke, a placket)."""
        ys = self.heights()
        az = 2 * np.pi * np.arange(cols) / cols
        verts = self.point(az[None, :], ys[:, None]).reshape(-1, 3)
        faces = orient(verts, grid_faces(len(ys), cols), axis_y=True)
        mats: str | list[str] = material
        if paint is not None:                                    # faces are stored row by row, column by column
            col = (np.arange(cols) + 0.5) * 360.0 / cols
            col = (col + 180.0) % 360.0 - 180.0
            row = 0.5 * (ys[:-1] + ys[1:])
            mats = [paint(float(a), float(y)) or material for y in row for a in col]
        return Part("torso", verts, faces, mats, weights=chest_weights(len(verts)))

    def shell(self, name: str, material: str, *, offset: float, open_deg: float, y_top: float, y_bottom: float | None = None,
              cols: int = 80, flare: float = 0.0) -> Part:
        """A garment worn over the bust and left open at the front by ``open_deg`` to either side."""
        ys = self.heights(y_top, y_bottom, 26)
        az = np.radians(np.linspace(open_deg, 360.0 - open_deg, cols))
        tt = (ys[0] - ys) / (ys[0] - ys[-1])
        off = (0.0015 + (offset - 0.0015) * smoothstep(0.0, 0.07, tt) + flare * tt)[:, None]     # closes onto the bust at the neckline
        verts = self.point(az[None, :], ys[:, None], off).reshape(-1, 3)
        faces = orient(verts, grid_faces(len(ys), cols, wrap=False), axis_y=True)
        return Part(name, verts, faces, material, weights=chest_weights(len(verts)))

    def edge(self, name: str, material: str, *, offset: float, open_deg: float, y_top: float, y_bottom: float | None = None,
             radius: float = 0.004) -> list[Part]:
        """Trim along both front edges of a shell and around its neckline."""
        ys = self.heights(y_top, y_bottom, 26)
        parts = []
        for sign in (1.0, -1.0):
            az = np.radians(open_deg * sign)
            tt = (ys[0] - ys) / (ys[0] - ys[-1])
            path = self.point(np.full(len(ys), az), ys, 0.0015 + (offset - 0.0015) * smoothstep(0.0, 0.07, tt) + radius * 0.4)
            parts.append(tube(f"{name}_{'l' if sign > 0 else 'r'}", path, radius, sides=8, material=material))
        az = np.radians(np.linspace(open_deg, 360.0 - open_deg, 60))
        parts.append(tube(f"{name}_neck", self.point(az, np.full(len(az), y_top), 0.0015 + radius * 0.4), radius, sides=8, material=material))
        for p in parts:
            p.weights = chest_weights(len(p.verts))
        return parts

    NECK_BASE = (0.0, -0.012, -0.018)

    def neck_axis(self, y) -> np.ndarray:
        """Where the neck's centre line is at a height: z for a given y."""
        base, top = np.array(self.NECK_BASE), np.asarray(self.spec.neck_top, dtype=float)
        return base[2] + (top[2] - base[2]) * (np.asarray(y, dtype=float) - base[1]) / (top[1] - base[1])

    def neck(self, head_centre: np.ndarray, material: str = "skin") -> Part:
        s = self.spec
        base = np.array(self.NECK_BASE)
        top = np.asarray(s.neck_top, dtype=float)
        t = np.linspace(0, 1, 9)
        path = base[None, :] + (top - base)[None, :] * t[:, None]
        radius = s.neck_r * (1.08 - 0.12 * np.sin(np.pi * t) + 0.02 * t)
        part = tube("neck", path, radius, sides=24, material=material, up=(0.0, 0.0, 1.0), cap=False)
        y = part.verts[:, 1]
        part.weights = blend_weights(y, 0.03, float(top[1]) - 0.015)
        return part

    def collar(self, name: str, material: str, *, y: float = 0.05, height: float = 0.013, thickness: float = 0.0055, gap_deg: float = 0.0) -> Part:
        """A band collar standing around the base of the neck. ``gap_deg`` leaves it open at the front."""
        s = self.spec
        az = np.radians(np.linspace(gap_deg, 360.0 - gap_deg, 64, endpoint=gap_deg > 0))
        r = s.neck_r + 0.0035
        path = np.stack([r * np.sin(az), np.full(len(az), y), float(self.neck_axis(y)) + r * np.cos(az)], axis=-1)
        part = tube(name, path, thickness, closed=gap_deg == 0, sides=10, material=material, flatten=height / thickness)
        part.weights = chest_weights(len(part.verts))
        return part

    def chain(self, name: str, material: str, *, drop: float = 0.075, span_deg: float = 58.0, radius: float = 0.0026, offset: float = 0.004) -> Part:
        """A necklace: hangs from the sides of the neck across the chest."""
        az = np.radians(np.linspace(-span_deg, span_deg, 48))
        t = az / np.radians(span_deg)
        y = 0.012 - drop * (1 - t**2) ** 0.9
        path = self.point(az, y, offset)
        part = tube(name, path, radius, sides=8, material=material)
        part.weights = chest_weights(len(part.verts))
        return part

    def button(self, name: str, material: str, y: float, *, radius: float = 0.0045, az_deg: float = 0.0, offset: float = 0.001) -> Part:
        p = self.point(np.radians(az_deg), np.asarray(y, dtype=float), offset)
        part = ellipsoid(name, p, (radius, radius, radius * 0.55), rows=6, cols=10, material=material)
        part.weights = chest_weights(len(part.verts))
        return part


def chest_weights(n: int) -> dict[str, np.ndarray]:
    return {"Chest": np.ones(n), "Neck": np.zeros(n), "Head": np.zeros(n)}


def blend_weights(y: np.ndarray, y_low: float, y_high: float) -> dict[str, np.ndarray]:
    """Chest below ``y_low``, Head above ``y_high``, and the Neck bone carrying the stretch between them."""
    t = smoothstep(y_low, y_high, y)
    return {"Chest": (1 - t) ** 2, "Neck": 2 * t * (1 - t), "Head": t**2}
