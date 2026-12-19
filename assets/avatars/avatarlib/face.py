"""A parametric stylised head whose every pose is the same mesh evaluated with other numbers.

The head is one surface, a radius for each direction from its centre, sampled on a grid whose pole
sits in the mouth: the grid's first ring is the lip line, the next rings are the lips, and the rest
spread over the face like the rings of muscle around a real mouth. Opening the jaw, spreading or
rounding the lips, raising a brow or closing an eye only changes the numbers the same functions are
given, so a shape key is simply the head built again in another pose, with identical topology.

Head space: the head's centre is the origin, +Y up, +Z out of the face, +X the character's left.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .geometry import Part, direction, ellipsoid, face_normals, fan, grid_faces, normalize, orient, rotate_x, rotation, smoothstep

X_AXIS = np.array([1.0, 0.0, 0.0])
Y_AXIS = np.array([0.0, 1.0, 0.0])
Z_AXIS = np.array([0.0, 0.0, 1.0])

#: Everything a pose can change. All zero is the rest pose.
POSE = {
    "jaw": 0.0, "open_u": 0.0, "open_l": 0.0, "wide": 0.0, "pucker": 0.0, "corner_l": 0.0, "corner_r": 0.0, "press": 0.0,
    "tuck": 0.0, "tongue_up": 0.0, "tongue_out": 0.0, "blink_l": 0.0, "blink_r": 0.0, "eyewide_l": 0.0, "eyewide_r": 0.0,
    "squint_l": 0.0, "squint_r": 0.0, "brow_inner": 0.0, "brow_down_l": 0.0, "brow_down_r": 0.0, "brow_outer_l": 0.0, "brow_outer_r": 0.0,
}

#: The 15 Oculus visemes as poses. ``jaw`` 1 is the widest the jaw goes; lip values are radians on the head.
VISEME_POSES = {
    "sil": {},
    "PP": {"press": 1.0},
    "FF": {"jaw": 0.05, "tuck": 1.0, "open_u": 0.022},
    "TH": {"jaw": 0.16, "open_u": 0.022, "open_l": 0.012, "tongue_out": 1.0},
    "DD": {"jaw": 0.13, "open_u": 0.026, "open_l": 0.016, "wide": 0.06, "tongue_up": 1.0},
    "kk": {"jaw": 0.22, "open_u": 0.02, "open_l": 0.012, "wide": 0.04},
    "CH": {"jaw": 0.12, "pucker": 0.75, "wide": -0.34, "open_u": 0.034, "open_l": 0.03},
    "SS": {"jaw": 0.05, "wide": 0.14, "open_u": 0.026, "open_l": 0.022, "corner_l": 0.008, "corner_r": 0.008},
    "nn": {"jaw": 0.11, "open_u": 0.018, "open_l": 0.012, "tongue_up": 0.8},
    "RR": {"jaw": 0.15, "pucker": 0.45, "wide": -0.22, "open_u": 0.022, "open_l": 0.02},
    "aa": {"jaw": 0.86, "open_u": 0.03, "open_l": 0.012, "wide": -0.06},
    "E": {"jaw": 0.46, "wide": 0.17, "open_u": 0.032, "open_l": 0.018, "corner_l": 0.012, "corner_r": 0.012},
    "I": {"jaw": 0.22, "wide": 0.3, "open_u": 0.032, "open_l": 0.022, "corner_l": 0.02, "corner_r": 0.02},
    "O": {"jaw": 0.56, "pucker": 0.7, "wide": -0.42, "open_u": 0.028, "open_l": 0.026},
    "U": {"jaw": 0.24, "pucker": 1.0, "wide": -0.62, "open_u": 0.02, "open_l": 0.02},
}

#: Expression shape keys (ARKit names) as poses.
EXPRESSION_POSES = {
    "eyeBlinkLeft": {"blink_l": 1.0},
    "eyeBlinkRight": {"blink_r": 1.0},
    "eyeWideLeft": {"eyewide_l": 1.0},
    "eyeWideRight": {"eyewide_r": 1.0},
    "eyeSquintLeft": {"squint_l": 1.0},
    "eyeSquintRight": {"squint_r": 1.0},
    "browInnerUp": {"brow_inner": 1.0},
    "browDownLeft": {"brow_down_l": 1.0},
    "browDownRight": {"brow_down_r": 1.0},
    "browOuterUpLeft": {"brow_outer_l": 1.0},
    "browOuterUpRight": {"brow_outer_r": 1.0},
    "mouthSmileLeft": {"corner_l": 0.05, "wide": 0.07, "squint_l": 0.25},
    "mouthSmileRight": {"corner_r": 0.05, "wide": 0.07, "squint_r": 0.25},
    "jawOpen": {"jaw": 1.0},
}
#: A closing lid travels over a curved eye, and a shape key moves in a straight line. These two keys hold the
#: difference at the half-way point; a player that sets them to 4w(1-w) alongside a blink of w gets the curve.
ARC_KEYS = {"eyeBlinkLeft_arc": "blink_l", "eyeBlinkRight_arc": "blink_r"}


def shape_key_names() -> tuple[str, ...]:
    return tuple(f"viseme_{v}" for v in VISEME_POSES) + tuple(EXPRESSION_POSES) + tuple(ARC_KEYS)


@dataclass
class Beard:
    thickness: float = 0.0045
    moustache: float = 1.0          # 0 leaves the upper lip bare
    cheek_line: float = 0.5         # how steeply the edge climbs towards the ear


@dataclass
class FaceSpec:
    """The numbers that make one face different from the next. Lengths in metres, angles in degrees."""

    # skull
    rx: float = 0.098
    ry: float = 0.118
    rz: float = 0.108
    jaw_taper: float = 0.20
    back_taper: float = 0.16
    crown: float = 0.03
    chin: float = 0.05
    chin_el: float = -66.0
    cheek: float = 0.025
    # nose
    nose_tip: float = 0.105
    nose_w: float = 0.075           # radians
    nose_len: float = 0.085
    nose_el: float = -21.0
    bridge: float = 0.03
    nostril: float = 0.028
    # mouth
    mouth_el: float = -39.0
    mouth_a: float = 0.20           # half-width of the lip line, radians
    lip_h: float = 0.05             # height of the upper lip, radians
    lower_lip: float = 1.3          # the lower lip is this much taller
    lip_out_u: float = 0.003
    lip_out_l: float = 0.004
    lip_in: float = 0.0012
    bow: float = 0.008
    rest_gap: float = 0.004         # half the gap between the lips at rest, radians: reads as the mouth line
    jaw_deg: float = 20.0
    pucker_m: float = 0.006
    # eyes
    eye_az: float = 19.5
    eye_el: float = -5.0
    eye_rx: float = 0.019
    eye_ry: float = 0.0195
    eye_depth: float = 0.006
    eye_inset: float = 0.0014
    eye_tilt: float = 4.0           # the outer corner sits this much higher
    iris: float = 0.6
    gaze_in: float = 0.08           # the iris sits this far towards the nose, in eye units
    pupil: float = 0.28
    lid_open: float = 0.45          # where the upper lid rests: 1 is fully open
    lid_slant: float = 0.06
    lid_low: float = -0.74
    lash: float = 0.1               # height of the lash line, in eye units
    # brows
    brow_el: float = 10.5
    brow_az: tuple[float, float] = (5.5, 37.0)
    brow_h: float = 0.0065
    brow_th: float = 0.0032
    brow_arch: float = 3.0
    brow_tilt: float = 0.0          # positive lifts the inner end
    ears: bool = True
    beard: Beard | None = None
    segments: int = 72


class Face:
    def __init__(self, spec: FaceSpec):
        self.spec = s = spec
        self.A = direction(0.0, s.mouth_el)                     # out of the mouth
        self.V = direction(0.0, s.mouth_el + 90.0)              # up the face, at right angles to it
        # Rings: the lip line, four across the lip, then wider and wider steps to the back of the head.
        rho = list(np.linspace(s.rest_gap, s.lip_h, 5))
        while rho[-1] < 3.02:
            r = rho[-1]
            rho.append(r + 0.02 + 0.045 * float(smoothstep(0.35, 1.2, r)) + 0.09 * float(smoothstep(1.4, 2.6, r)))
        self.rho = np.array(rho[:-1] if rho[-1] > 3.08 else rho)
        self.phi = 2 * np.pi * np.arange(s.segments) / s.segments
        self.inner_depth = np.array([0.014, 0.008, 0.0035])    # rows inside the mouth, deepest first
        self.dir_chin = direction(0.0, s.chin_el)
        self.hinge = np.array([0.0, -0.012, 0.004])
        self.mouth_point = self.radius(self.A) * self.A

    # ------------------------------------------------------------------ the skull as a radius per direction
    def radius(self, d: np.ndarray) -> np.ndarray:
        s = self.spec
        dx, dy, dz = d[..., 0], d[..., 1], d[..., 2]
        low = smoothstep(0.10, 0.95, -dy)
        front = smoothstep(-0.3, 0.6, dz)
        rx = s.rx * (1 - s.jaw_taper * low)
        rz = s.rz * (1 - s.back_taper * low * (1 - front))
        ry = s.ry * (1 + s.crown * smoothstep(0.2, 1.0, dy))
        r = 1.0 / np.sqrt((dx / rx) ** 2 + (dy / ry) ** 2 + (dz / rz) ** 2)

        def bump(centre: np.ndarray, sigma: float) -> np.ndarray:
            return np.exp(-np.maximum(0.0, 2.0 * (1.0 - d @ centre)) / (2 * sigma * sigma))

        def bump2(az: float, el: float, sig_h: float, sig_v: float) -> np.ndarray:
            c = direction(az, el)
            side = normalize(np.cross(Y_AXIS, c))
            up = np.cross(c, side)
            h, v = d @ side, d @ up
            return np.exp(-0.5 * ((h / sig_h) ** 2 + (v / sig_v) ** 2)) * (d @ c > 0)

        r = r * (1 + s.chin * bump(self.dir_chin, 0.20))
        r = r * (1 + s.nose_tip * bump2(0.0, s.nose_el, s.nose_w, s.nose_len) + s.bridge * bump2(0.0, s.nose_el + 13.0, 0.05, 0.14))
        for side in (-1.0, 1.0):
            r = r * (1 + s.nostril * bump2(side * 5.5, s.nose_el - 3.5, 0.038, 0.035))
            r = r * (1 + s.cheek * bump(direction(side * 30.0, -24.0), 0.22))
            r = r * (1 - 0.03 * bump(direction(side * s.eye_az, s.eye_el), 0.17))
        return r

    def surface(self, az, el) -> np.ndarray:
        d = direction(az, el)
        return self.radius(d)[..., None] * d

    def frame(self, az: float, el: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """A point on the skin with its outward normal and the 'left' and 'up' directions along the skin."""
        p = self.surface(az, el)
        e = 0.6
        t_az = self.surface(az + e, el) - self.surface(az - e, el)
        t_el = self.surface(az, el + e) - self.surface(az, el - e)
        n = normalize(np.cross(t_el, t_az))
        n = n if n @ p > 0 else -n
        return p, n, normalize(t_az), normalize(t_el)

    # ------------------------------------------------------------------ the head surface in a pose
    def _chart(self, rho: np.ndarray, pose: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Where each grid vertex sits around the mouth (u across, v up, radians), and its lip coordinate t."""
        s = self.spec
        sin, cos = np.sin(self.phi)[None, :], np.cos(self.phi)[None, :]
        rho = rho[:, None]
        up, lo = np.clip(sin, 0, 1) ** 0.6, np.clip(-sin, 0, 1) ** 0.6
        f_lip = 1 - smoothstep(0.0, 0.30, rho)
        f_wide = 1 - smoothstep(0.05, 0.55, rho)
        f_corner = 1 - smoothstep(0.03, 0.50, rho)
        t = (rho - s.rest_gap) / (s.lip_h - s.rest_gap)
        rho_p = rho + (pose["open_u"] * up + pose["open_l"] * lo) * f_lip - pose["press"] * s.rest_gap * np.exp(-((rho - s.rest_gap) / 0.012) ** 2)
        a = s.mouth_a * (1 + pose["wide"] * f_wide)
        u = np.sqrt(rho_p**2 + a**2) * cos
        v = rho_p * sin * (1 + (s.lower_lip - 1) * np.exp(-((rho / 0.1) ** 2)) * (sin < 0))
        v = v + (pose["corner_l"] * np.clip(cos, 0, 1) ** 3 + pose["corner_r"] * np.clip(-cos, 0, 1) ** 3) * f_corner
        v = v + pose["tuck"] * 0.034 * lo * f_lip
        v = v - s.bow * np.exp(-((u / 0.045) ** 2)) * np.exp(-(((t - 1) / 0.45) ** 2)) * np.clip(sin, 0, 1) ** 0.5
        return u, v, np.broadcast_to(t, u.shape)

    def _to_direction(self, u: np.ndarray, v: np.ndarray) -> np.ndarray:
        theta = np.sqrt(u * u + v * v)
        sinc = np.where(theta > 1e-9, np.sin(theta) / np.maximum(theta, 1e-9), 1.0)
        return np.cos(theta)[..., None] * self.A + (sinc * u)[..., None] * X_AXIS + (sinc * v)[..., None] * self.V

    def jaw_mask(self, rho: np.ndarray) -> np.ndarray:
        """How much of the jaw's swing each grid vertex takes: the lower lip and chin fully, the cheeks partly."""
        s = self.spec
        sin, cos = np.sin(self.phi)[None, :], np.cos(self.phi)[None, :]
        rho = rho[:, None]
        v_ref = (rho + 0.06 * (1 - smoothstep(0.0, 0.30, rho))) * sin          # as if the lips were a little apart
        u0 = np.sqrt(rho**2 + s.mouth_a**2) * cos
        theta0 = np.sqrt(u0**2 + (rho * sin) ** 2)
        return smoothstep(0.0, 0.05, -v_ref) * (1 - smoothstep(0.55, 1.15, np.abs(u0))) * (1 - smoothstep(0.75, 1.25, theta0))

    def head_points(self, pose: dict) -> tuple[np.ndarray, np.ndarray]:
        """Head vertices as (rows, segments, 3), rows running from deep inside the mouth to the back, and the pole."""
        s = self.spec
        u, v, t = self._chart(self.rho, pose)
        d = self._to_direction(u, v)
        sin = np.sin(self.phi)[None, :]
        lo = np.clip(-sin, 0, 1) ** 0.6
        rho = self.rho[:, None]
        bulge = np.where(sin > 0, s.lip_out_u, s.lip_out_l) * np.sin(np.pi * np.clip(t, 0, 1)) ** 0.75 * np.abs(sin) ** 0.6
        bulge = bulge * (1 + 0.35 * pose["pucker"] - 0.5 * pose["press"])
        dip = s.lip_in * np.exp(-((t / 0.25) ** 2)) + pose["tuck"] * 0.0025 * lo * np.exp(-((rho / 0.05) ** 2))
        outer = (self.radius(d) + bulge - dip)[..., None] * d
        outer = outer + self.A * (pose["pucker"] * s.pucker_m * (1 - smoothstep(0.02, 0.40, rho)))[..., None]
        inner = outer[0][None, :, :] - self.inner_depth[:, None, None] * d[0][None, :, :]
        mask = self.jaw_mask(self.rho)
        angle = np.radians(s.jaw_deg) * pose["jaw"]
        outer = rotate_x(outer, self.hinge, angle * mask)
        inner = rotate_x(inner, self.hinge, np.broadcast_to(angle * mask[0][None, :], inner.shape[:2]))
        pole = -self.A * self.radius(-self.A)
        return np.concatenate([inner, outer]), pole

    def head(self, poses: dict[str, dict]) -> Part:
        rows, pole = self.head_points(POSE)
        n_rows, seg = rows.shape[0], rows.shape[1]
        verts = np.concatenate([rows.reshape(-1, 3), pole[None, :]])
        faces = np.concatenate([grid_faces(n_rows, seg), fan(n_rows * seg, (n_rows - 1) * seg + np.arange(seg))])
        faces = orient(verts, faces)
        k = len(self.inner_depth)
        band = np.repeat(np.arange(n_rows - 1), seg)
        mats = np.where(band < k - 1, "mouth", np.where(band < k + 4, "lips", "skin")).tolist() + ["skin"] * seg
        keys = {}
        for name, pose in poses.items():
            r, p = self.head_points(pose)
            keys[name] = np.concatenate([r.reshape(-1, 3), p[None, :]])
        return Part("head", verts, faces, mats, keys)

    # ------------------------------------------------------------------ a layer lying on the skin (beard)
    def beard(self, poses: dict[str, dict]) -> Part | None:
        b = self.spec.beard
        if b is None:
            return None
        s = self.spec
        sin, cos = np.sin(self.phi)[None, :], np.cos(self.phi)[None, :]
        rho = self.rho[:, None]
        u0 = np.sqrt(rho**2 + s.mouth_a**2) * cos
        v0 = rho * sin
        au = np.abs(u0)
        below = smoothstep(0.0, 0.05, (-0.105 + b.cheek_line * np.maximum(au - 0.26, 0.0)) - v0)       # chin, jaw, lower cheeks
        below = below * (1 - smoothstep(1.0, 1.3, au)) * (1 - smoothstep(0.95, 1.3, np.sqrt(u0**2 + v0**2)))
        tache = b.moustache * smoothstep(s.lip_h * 1.05, s.lip_h * 1.5, v0) * (1 - smoothstep(0.115, 0.15, v0)) * (1 - smoothstep(s.mouth_a * 1.15, s.mouth_a * 1.5, au))
        sides = b.moustache * smoothstep(s.mouth_a * 1.02, s.mouth_a * 1.2, au) * (1 - smoothstep(s.mouth_a * 1.55, s.mouth_a * 1.9, au))
        sides = sides * (1 - smoothstep(0.08, 0.13, v0)) * smoothstep(-0.2, -0.1, v0)
        mask = np.clip(np.maximum(np.maximum(below, tache), sides), 0, 1)
        mask = mask * (rho > s.lip_h * 1.02)                                                            # never on the lips
        lift = -0.0009 + (b.thickness + 0.0009) * smoothstep(0.12, 0.75, mask)                         # under the skin where there is none
        k = len(self.inner_depth)

        def points(pose: dict) -> np.ndarray:
            rows, _ = self.head_points(pose)
            outer = rows[k:]
            centre_dir = normalize(outer)
            return (outer + centre_dir * lift[..., None]).reshape(-1, 3)

        n_rows, seg = len(self.rho), s.segments
        faces = grid_faces(n_rows, seg)
        m = mask.reshape(-1)
        faces = faces[np.max(m[faces], axis=1) > 0.02]
        verts = points(POSE)
        faces = orient(verts, faces)
        used = np.unique(faces)
        remap = -np.ones(len(verts), dtype=np.int64)
        remap[used] = np.arange(len(used))
        return Part("beard", verts[used], remap[faces], "beard", {name: points(pose)[used] for name, pose in poses.items()})

    # ------------------------------------------------------------------ inside the mouth
    def mouth_parts(self, poses: dict[str, dict]) -> list[Part]:
        s = self.spec
        m0, a, v_up = self.mouth_point, self.A, self.V
        jaw = np.radians(s.jaw_deg)

        def arch(radius: float, rows: list[tuple[float, float]], with_jaw: bool):
            psi = np.radians(np.linspace(-78, 78, 15))
            centre = m0 - a * (0.006 + radius)
            pts = [centre + X_AXIS * (radius * np.sin(psi))[:, None] + a * ((radius - inward) * np.cos(psi))[:, None] + v_up * height
                   for height, inward in rows]
            base = np.stack(pts)                                                        # (rows, 15, 3)

            def at(pose: dict) -> np.ndarray:
                return (rotate_x(base, self.hinge, jaw * pose["jaw"]) if with_jaw else base).reshape(-1, 3)

            verts = at(POSE)
            faces = orient(verts, grid_faces(len(rows), 15, wrap=False), outward_from=centre)
            return verts, faces, at

        parts = []
        verts, faces, at = arch(0.024, [(0.011, 0.0), (0.002, 0.0), (0.001, 0.002)], with_jaw=False)
        parts.append(Part("teeth_upper", verts, faces, "teeth"))
        verts, faces, at = arch(0.0225, [(-0.002, 0.002), (-0.003, 0.0), (-0.012, 0.0)], with_jaw=True)
        parts.append(Part("teeth_lower", verts, faces, "teeth", {n: at(p) for n, p in poses.items()}))

        tongue = ellipsoid("tongue", m0 - a * 0.034 - v_up * 0.011, (0.019, 0.007, 0.024), rows=8, cols=14, material="tongue",
                           rot=np.stack([X_AXIS, v_up, a], axis=1))
        local_front = (tongue.verts - (m0 - a * 0.034 - v_up * 0.011)) @ a

        def tongue_at(pose: dict) -> np.ndarray:
            tip = smoothstep(-0.004, 0.02, local_front)
            p = tongue.verts + v_up * (0.009 * pose["tongue_up"] * tip)[:, None] + (a * 0.011 + v_up * 0.004) * pose["tongue_out"]
            return rotate_x(p, self.hinge, jaw * pose["jaw"])

        tongue.keys = {n: tongue_at(p) for n, p in poses.items()}
        parts.append(tongue)

        bag_centre = m0 - a * 0.036 - v_up * 0.004
        bag = ellipsoid("mouth_bag", bag_centre, (0.036, 0.024, 0.022), rows=10, cols=18, material="mouth", rot=np.stack([X_AXIS, v_up, a], axis=1))
        drop = smoothstep(0.006, -0.012, (bag.verts - bag_centre) @ v_up)                 # the lower half goes with the jaw

        def bag_at(pose: dict) -> np.ndarray:
            return rotate_x(bag.verts, self.hinge, jaw * pose["jaw"] * drop)

        bag.keys = {n: bag_at(p) for n, p in poses.items()}
        parts.append(bag)
        return parts

    # ------------------------------------------------------------------ eyes, lids, lashes
    def eye_parts(self, side: int, poses: dict[str, dict], lash_material: str = "lash") -> list[Part]:
        s = self.spec
        tag = "l" if side > 0 else "r"
        # The eye is a dome raised out of the skin itself, so its rim can never float above the head:
        # (ex, ey) are laid out along the skin around the eye's direction and pushed outwards.
        d0 = direction(side * s.eye_az, s.eye_el)
        e1 = normalize(np.cross(Y_AXIS, d0))                      # along the skin towards larger azimuth
        e2 = np.cross(d0, e1)                                     # along the skin, upwards
        roll = np.radians(s.eye_tilt) * side
        e1, e2 = e1 * np.cos(roll) + e2 * np.sin(roll), e2 * np.cos(roll) - e1 * np.sin(roll)
        r0 = float(self.radius(d0))
        centre = d0 * r0
        w = d0

        def place(ex, ey, lift: float = 0.0, grow: float = 1.0) -> np.ndarray:
            ex, ey = np.asarray(ex, dtype=np.float64), np.asarray(ey, dtype=np.float64)
            h, v = s.eye_rx * grow * ex / r0, s.eye_ry * grow * ey / r0
            d = normalize(d0 + h[..., None] * e1 + v[..., None] * e2)
            z = s.eye_depth * (1 - ex * ex - ey * ey) - s.eye_inset + lift
            return (self.radius(d) + z)[..., None] * d

        def disc(name: str, radius: float, material: str, lift: float, at=(0.0, 0.0), rings: int = 4, seg: int = 24) -> Part:
            rr = np.linspace(0, radius, rings + 1)[1:]
            ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
            ex = at[0] + rr[:, None] * np.cos(ang)[None, :]
            ey = at[1] + rr[:, None] * np.sin(ang)[None, :]
            verts = np.concatenate([place(ex, ey, lift).reshape(-1, 3), place(np.array(at[0]), np.array(at[1]), lift)[None, :]])
            faces = np.concatenate([grid_faces(rings, seg), fan(rings * seg, np.arange(seg))])
            return Part(f"{name}_{tag}", verts, orient(verts, faces, outward_from=centre - w * 0.05), material)

        parts = [
            disc("eye", 1.0, "eye_white", 0.0, rings=7, seg=32),
            disc("iris", s.iris, "iris", 0.00025, at=(-side * s.gaze_in, 0.0), rings=3),
            disc("pupil", s.pupil, "pupil", 0.00045, at=(-side * s.gaze_in, 0.0), rings=2, seg=18),
            disc("glint", 0.1, "glint", 0.0007, at=(0.2 - side * s.gaze_in, 0.3), rings=1, seg=10),
        ]

        q = np.linspace(-0.975, 0.975, 21)
        top = np.sqrt(1 - q * q)
        outer = q * side

        def upper_edge(pose: dict) -> np.ndarray:
            opened = np.clip(s.lid_open + s.lid_slant * outer + 0.35 * pose[f"eyewide_{tag}"], -0.2, 0.93) * top
            closed = (s.lid_low + 0.03) * top
            return opened + (closed - opened) * pose[f"blink_{tag}"]

        def lower_edge(pose: dict) -> np.ndarray:
            return (s.lid_low + 0.42 * pose[f"squint_{tag}"]) * top

        rows_s = np.linspace(0, 1, 7)

        def upper(pose: dict) -> np.ndarray:
            ey = top[None, :] + (upper_edge(pose) - top)[None, :] * rows_s[:, None]
            return place(np.broadcast_to(q, ey.shape), ey, lift=0.0010, grow=1.05).reshape(-1, 3)

        def lower(pose: dict) -> np.ndarray:
            ey = -top[None, :] + (lower_edge(pose) + top)[None, :] * rows_s[:4, None] / rows_s[3]
            return place(np.broadcast_to(q, ey.shape), ey, lift=0.0009, grow=1.05).reshape(-1, 3)

        def lashes(pose: dict) -> np.ndarray:
            edge = upper_edge(pose)
            thick = s.lash * (0.55 + 0.45 * np.clip(outer + 0.4, 0, 1)) * top ** 0.5
            ey = np.stack([edge + 0.015, edge - thick])
            return place(np.broadcast_to(q, ey.shape), ey, lift=0.0014, grow=1.06).reshape(-1, 3)

        for name, fn, n_rows, material in (("lid_upper", upper, 7, "skin"), ("lid_lower", lower, 4, "skin"), ("lash", lashes, 2, lash_material)):
            verts = fn(POSE)
            faces = orient(verts, grid_faces(n_rows, len(q), wrap=False), outward_from=centre - w * 0.05)
            keys = {k: fn(pose) for k, pose in poses.items()}
            parts.append(Part(f"{name}_{tag}", verts, faces, material, keys))
        return parts

    # ------------------------------------------------------------------ brows
    def brow(self, side: int, poses: dict[str, dict]) -> Part:
        s = self.spec
        tag = "l" if side > 0 else "r"
        n_s, n_ring = 14, 8
        ss = np.linspace(0, 1, n_s)

        def points(pose: dict) -> np.ndarray:
            inner, down, outer = pose["brow_inner"], pose[f"brow_down_{tag}"], pose[f"brow_outer_{tag}"]
            az = side * (s.brow_az[0] + (s.brow_az[1] - s.brow_az[0]) * ss - 1.6 * down * (1 - ss))
            el = (s.brow_el + s.brow_arch * np.sin(np.pi * ss**0.8) + s.brow_tilt * (0.5 - ss) * 2
                  + 6.0 * inner * (1 - ss) ** 1.6 - 4.5 * down * (1 - 0.5 * ss) + 5.0 * outer * ss**1.4)
            ring_pts = []
            for i in range(n_s):
                p, n, _, t_up = self.frame(float(az[i]), float(el[i]))
                h = s.brow_h * (0.6 + 0.4 * np.sin(np.pi * min(1.0, ss[i] * 1.2)) ** 0.6) * np.sqrt(np.sin(np.pi * (0.04 + 0.92 * ss[i])))
                psi = np.linspace(0, 2 * np.pi, n_ring, endpoint=False)
                ring_pts.append(p + (0.5 * h * np.cos(psi))[:, None] * t_up + (s.brow_th * (0.3 + 0.7 * np.sin(psi)))[:, None] * n)
            first, last = np.mean(ring_pts[0], axis=0), np.mean(ring_pts[-1], axis=0)
            return np.concatenate([np.concatenate(ring_pts), first[None, :], last[None, :]])

        verts = points(POSE)
        base = n_s * n_ring
        faces = np.concatenate([grid_faces(n_s, n_ring), fan(base, np.arange(n_ring)), fan(base + 1, (n_s - 1) * n_ring + np.arange(n_ring))])
        # a brow is a tube, so "outwards" is away from its own centre line
        mid = verts[faces].mean(axis=1)
        line = verts[:base].reshape(n_s, n_ring, 3).mean(axis=1)
        nearest = line[np.argmin(np.linalg.norm(mid[:, None, :] - line[None, :, :], axis=-1), axis=1)]
        if np.sum(np.einsum("ij,ij->i", face_normals(verts, faces), mid - nearest)) < 0:
            faces = faces[:, ::-1].copy()
        return Part(f"brow_{tag}", verts, faces, "brow", {k: points(pose) for k, pose in poses.items()})

    def ear(self, side: int) -> Part:
        p, n, _, _ = self.frame(side * 88.0, -7.0)
        return ellipsoid(f"ear_{'l' if side > 0 else 'r'}", p - n * 0.003, (0.007, 0.024, 0.0145), rows=8, cols=12, material="skin",
                         rot=rotation(-8.0, side * 22.0, 0.0))

    # ------------------------------------------------------------------ everything that moves with the face
    def build(self, lash_material: str = "lash") -> list[Part]:
        poses = all_poses()
        parts = [self.head(poses)]
        beard = self.beard(poses)
        if beard is not None:
            parts.append(beard)
        parts += self.mouth_parts(poses)
        for side in (1, -1):
            parts += self.eye_parts(side, poses, lash_material)
            parts.append(self.brow(side, poses))
            if self.spec.ears:
                parts.append(self.ear(side))
        return parts


def all_poses() -> dict[str, dict]:
    """Shape key name -> full pose, in the order the keys are written to the model."""
    out: dict[str, dict] = {}
    for name, pose in VISEME_POSES.items():
        out[f"viseme_{name}"] = {**POSE, **pose}
    for name, pose in EXPRESSION_POSES.items():
        out[name] = {**POSE, **pose}
    for name, channel in ARC_KEYS.items():
        out[name] = {**POSE, channel: 0.5, "_arc": channel}
    return out


def resolve_arc_keys(part: Part) -> None:
    """Turn the half-way blink poses into the correction a player adds on top of the straight-line blink."""
    for name, channel in ARC_KEYS.items():
        full = "eyeBlinkLeft" if channel == "blink_l" else "eyeBlinkRight"
        if name in part.keys and full in part.keys:
            half, end = part.keys[name], part.keys[full]
            part.keys[name] = part.verts + (half - 0.5 * (part.verts + end))
