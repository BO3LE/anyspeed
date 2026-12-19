"""Hair and head cloths. Each is a layer lying on the head: the skull's own surface pushed outwards.

Where a layer should end (a hairline, the edge of a cloth around the face) it is not cut: it dips
just under the skin instead, so its visible edge is the smooth line where the two surfaces cross,
whatever the mesh underneath looks like.
"""
from __future__ import annotations

import numpy as np

from .body import Body, blend_weights
from .face import Face
from .geometry import Part, direction, ellipsoid, fan, grid_faces, normalize, orient, rotation, smoothstep, tube


def hairline(points: list[tuple[float, float]]):
    """A hairline as elevation (degrees) for each azimuth, from control points on one side (azimuth 0..180)."""
    az, el = np.array(points, dtype=float).T
    dense = np.arange(-180.0, 181.0)
    raw = np.interp(np.abs(dense), az, el)
    win = np.hanning(15)
    smooth = np.convolve(np.pad(raw, 7, mode="wrap"), win / win.sum(), mode="valid")

    def at(az_deg):
        a = (np.asarray(az_deg, dtype=float) + 180.0) % 360.0 - 180.0
        return np.interp(a, dense, smooth)

    return at


def hair_cap(face: Face, line, thickness, *, name: str = "hair", material: str = "hair", rows: int = 26, cols: int = 80,
             ramp_deg: float = 14.0) -> Part:
    """Hair as a layer over the scalp, from the hairline to the crown. ``thickness(az_deg, el_deg)`` is in metres."""
    az = np.linspace(-180.0, 180.0, cols, endpoint=False)
    lowest = float(np.min(line(az))) - 10.0
    el = np.linspace(lowest, 86.0, rows)
    azg, elg = np.meshgrid(az, el)
    inside = elg - line(azg)                                           # degrees above the hairline
    lift = np.where(inside >= 0, thickness(azg, elg) * smoothstep(0.0, ramp_deg, inside), -0.003 * smoothstep(0.0, 6.0, -inside))
    d = direction(azg, elg)
    verts = ((face.radius(d) + lift)[..., None] * d).reshape(-1, 3)
    top = direction(0.0, 90.0)
    verts = np.concatenate([verts, (top * (face.radius(top) + float(thickness(np.array(0.0), np.array(90.0)))))[None, :]])
    faces = grid_faces(rows, cols)
    keep = np.max(inside.reshape(-1)[faces], axis=1) > -8.0
    faces = np.concatenate([faces[keep], fan(rows * cols, (rows - 1) * cols + np.arange(cols))])
    return _compact(Part(name, verts, orient(verts, faces), material))


def blobs(face: Face, name: str, material: str, items: list[tuple]) -> list[Part]:
    """Chunks of hair: (azimuth, elevation, lift, (rx, ry, rz), (rot x, rot y, rot z)) each, sitting on the scalp."""
    out = []
    for i, (az, el, lift, radii, rot) in enumerate(items):
        p, n, _, _ = face.frame(az, el)
        out.append(ellipsoid(f"{name}_{i}", p + n * lift, radii, rows=8, cols=12, material=material, rot=rotation(*rot) if rot else None))
    return out


def curls(face: Face, line, name: str, material: str, *, count: int, radius: tuple[float, float], lift: float, seed: int,
          min_el: float = -90.0, margin_deg: float = 4.0) -> list[Part]:
    """Round curls spread evenly over the hair region (a Fibonacci spiral, then jitter): a cloud of hair."""
    rng = np.random.default_rng(seed)
    out = []
    golden = np.pi * (3.0 - np.sqrt(5.0))
    n_try = count * 3
    for i in range(n_try):
        y = 1.0 - 2.0 * (i + 0.5) / n_try
        el = float(np.degrees(np.arcsin(y)))
        az = float((np.degrees(golden * i) + 180.0) % 360.0 - 180.0)
        if el < min_el or el < float(line(az)) + margin_deg:
            continue
        r = float(rng.uniform(*radius))
        d = direction(az + rng.uniform(-3, 3), el + rng.uniform(-3, 3))
        centre = d * (face.radius(d) + lift + rng.uniform(-0.004, 0.004))
        out.append(ellipsoid(f"{name}_{len(out)}", centre, (r, r * rng.uniform(0.9, 1.05), r), rows=7, cols=10, material=material))
    return out


def head_cloth(face: Face, body: Body, head_centre: np.ndarray, *, name: str, material: str, window, offset, el_low: float,
               wrap_deg: float, hem_y: float, flare: float = 0.05, fold_amp: float = 0.004, fold_n: int = 9, converge_deg: float = 0.0,
               clearance: float = 0.007, cols: int = 96, rows_head: int = 22, rows_hang: int = 16, seed: float = 0.0) -> Part:
    """A cloth over the head that falls to the shoulders: a ghutra, a shawl.

    ``window(az_deg, el_deg)`` is 1 where the face shows and 0 where the cloth covers the head; its
    half-way line is the cloth's edge. ``offset(az_deg, el_deg)`` is how far the cloth stands off the
    skull. Below ``el_low`` the cloth leaves the head and hangs, resting on the bust where the bust is
    wider; it wraps ``wrap_deg`` to either side of the back of the head.
    """
    step = 360.0 / cols
    k_edge = int(round(wrap_deg / step))
    back = np.arange(-cols // 2, cols // 2) * step                     # degrees from the back of the head
    az = 180.0 - back                                                  # as an azimuth from the front
    az_signed = (az + 180.0) % 360.0 - 180.0
    el = 90.0 - (90.0 - el_low) * np.linspace(0, 1, rows_head + 1)[1:] ** 0.9
    azg, elg = np.meshgrid(az_signed, el)
    show = window(azg, elg)
    lift = offset(azg, elg) * (1 - smoothstep(0.35, 0.65, show)) - 0.006 * smoothstep(0.35, 0.65, show)
    d = direction(azg, elg)
    head_rows = (face.radius(d) + lift)[..., None] * d + head_centre
    top = direction(0.0, 90.0)
    pole = top * (face.radius(top) + float(offset(np.array(0.0), np.array(90.0)))) + head_centre

    # The hanging part: straight down from the lowest row on the head, out to the bust where the bust is wider.
    start = head_rows[-1]
    az_b = np.arctan2(start[:, 0], start[:, 2])
    r0 = np.hypot(start[:, 0], start[:, 2])
    tau = np.linspace(0, 1, rows_hang + 1)[1:]
    hang = []
    for t in tau:
        y = start[:, 1] + (hem_y - start[:, 1]) * t
        edge = smoothstep(0.55, 1.0, np.abs(back) / wrap_deg)
        a = az_b + np.radians(converge_deg) * t * edge * np.sign(back) * -1.0
        free = r0 * (1 + flare * t)
        rest = np.where(y < body.y_max, body.radius(a, y) + clearance, 0.0)
        r = 0.5 * (free + rest + np.sqrt((free - rest) ** 2 + 0.012**2))
        r = r + fold_amp * np.sin(fold_n * np.radians(back) + seed) * smoothstep(0.0, 0.45, t)
        _, _, cz = body.section(y)
        cz = np.where(y < body.y_max, cz, 0.0) * smoothstep(0.0, 0.5, t)
        hang.append(np.stack([r * np.sin(a), y, cz + r * np.cos(a) * 1.0], axis=-1))
    hang_rows = np.stack(hang)

    verts = np.concatenate([head_rows.reshape(-1, 3), hang_rows.reshape(-1, 3), pole[None, :]])
    n_head = rows_head * cols
    faces_head = grid_faces(rows_head, cols)
    faces_head = faces_head[np.min(show.reshape(-1)[faces_head], axis=1) < 0.93]
    lo, hi = cols // 2 - k_edge, cols // 2 + k_edge                    # the columns the hanging cloth keeps
    junction = np.arange(lo, hi)
    faces_join = np.stack([n_head - cols + junction, n_head - cols + junction + 1, n_head + junction + 1, n_head + junction], axis=-1)
    faces_hang = grid_faces(rows_hang, cols, wrap=False, first=n_head)
    col = (faces_hang[:, 0] - n_head) % cols
    faces_hang = faces_hang[(col >= lo) & (col < hi)]
    faces = np.concatenate([faces_head, faces_join, faces_hang, fan(len(verts) - 1, np.arange(cols))[:, ::-1]])
    part = Part(name, verts, orient(verts, faces, outward_from=head_centre * np.array([0, 0.3, 0]), axis_y=False), material)
    part = _compact(part)
    part.weights = blend_weights(part.verts[:, 1], 0.03, float(head_centre[1]) - 0.085)
    return part


def band(face: Face, head_centre: np.ndarray, name: str, material: str, *, height: float, lift, radius: float = 0.0062, sides: int = 10) -> Part:
    """A cord lying around the head at a height above its centre (an agal, a headband). ``lift(az_deg, el_deg)`` in metres."""
    az = np.linspace(-180.0, 180.0, 72, endpoint=False)
    el = np.full_like(az, 30.0)
    for _ in range(12):                                                # find the elevation that gives this height
        d = direction(az, el)
        el = np.degrees(np.arcsin(np.clip(height / (face.radius(d) + lift(az, el)), -1, 1)))
    d = direction(az, el)
    path = (face.radius(d) + lift(az, el) + radius * 0.7)[:, None] * d + head_centre
    return tube(name, path, radius, closed=True, sides=sides, material=material)


def hoop(name: str, material: str, centre, *, radius: float = 0.02, thickness: float = 0.0022, turn_deg: float = 0.0) -> Part:
    """A ring hanging in a vertical plane: an earring."""
    ang = np.linspace(0, 2 * np.pi, 28, endpoint=False)
    ring = np.stack([np.zeros_like(ang), -radius + radius * np.cos(ang), radius * np.sin(ang)], axis=-1) @ rotation(0.0, turn_deg, 0.0).T
    return tube(name, ring + np.asarray(centre, dtype=float), thickness, closed=True, sides=8, material=material, up=(1.0, 0.0, 0.0))


def _compact(part: Part) -> Part:
    """Drop the vertices no face uses."""
    used = np.unique(part.faces)
    remap = -np.ones(len(part.verts), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return Part(part.name, part.verts[used], remap[part.faces], part.material)


__all__ = ["hairline", "hair_cap", "blobs", "curls", "head_cloth", "band", "hoop", "normalize"]
