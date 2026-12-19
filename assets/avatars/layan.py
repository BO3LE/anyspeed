"""Layan: emotional Arabic tarab. Emerald kaftan with gold embroidery lines, a loosely draped shawl, centre-parted hair.

Build:  /Applications/Blender.app/Contents/MacOS/Blender -b -t 1 --python assets/avatars/layan.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np

from avatarlib.body import BodySpec, chest_weights
from avatarlib.character import Character, Material, face_materials
from avatarlib.face import FaceSpec
from avatarlib.geometry import smoothstep, tube
from avatarlib.wear import hair_cap, hairline, head_cloth

FACE = FaceSpec(
    rx=0.096, ry=0.117, rz=0.106, jaw_taper=0.27, chin=0.045, cheek=0.035,
    nose_tip=0.085, nose_w=0.06, nose_len=0.075, bridge=0.02, nostril=0.02,
    mouth_a=0.185, lip_h=0.056, lower_lip=1.35, lip_out_u=0.0036, lip_out_l=0.0046,
    eye_rx=0.0205, eye_ry=0.0215, eye_tilt=6.0, lid_open=0.70, lash=0.16,
    brow_el=12.0, brow_h=0.0052, brow_th=0.0026, brow_arch=4.2,
    ears=False,
)

MATERIALS = {
    **face_materials(skin="#E2B48F", lips="#C25E68", hair="#2A1A14", iris="#5B3A22"),
    "hair": Material("#2A1A14", 0.5),
    "kaftan": Material("#12735A", 0.6),
    "gold_cloth": Material("#C9A24B", 0.42, metallic=0.6),
    "gold": Material("#D2AC55", 0.3, metallic=0.8),
    "gem": Material("#B02A3A", 0.15, metallic=0.2),
    "shawl": Material("#F1E7D8", 0.72, two_sided=True),
}

HAIRLINE = hairline([(0, 41), (25, 39), (45, 30), (60, 12), (72, -6), (88, -14), (110, -30), (150, -38), (180, -40)])


def hair_thickness(az, el):
    """Smooth hair with a parting down the middle."""
    return 0.0085 * (1.0 - 0.6 * np.exp(-((az / 3.5) ** 2)) * smoothstep(-0.2, 0.4, np.cos(np.radians(az)))) + 0.0 * el


def _outside(az, el):
    side = 61.0 - 9.0 * smoothstep(10.0, -45.0, el)
    return np.maximum(el - 55.0, np.abs(az) - side)


def window(az, el):
    return 1.0 - smoothstep(-4.0, 4.0, _outside(az, el))


def offset(az, el):
    return 0.012 + 0.008 * smoothstep(0.0, 25.0, _outside(az, el)) + 0.007 * smoothstep(20.0, -30.0, el) * smoothstep(40.0, 85.0, np.abs(az))


def outfit(face, body, head_centre):
    parts = [body.torso("kaftan", paint=lambda az, y: "gold_cloth" if abs(az) < 5.0 and y > -0.30 else None)]
    parts.append(body.collar("neckline", "gold", y=0.05, height=0.008, thickness=0.004))
    ys = np.linspace(0.034, -0.30, 40)
    for sign in (1.0, -1.0):                                               # piping along both sides of the placket
        path = body.point(np.full(len(ys), np.radians(5.0 * sign)), ys, 0.0012)
        piping = tube(f"placket_{'l' if sign > 0 else 'r'}", path, 0.0022, sides=8, material="gold")
        piping.weights = chest_weights(len(piping.verts))
        parts.append(piping)
    parts += [body.button(f"bead_{i}", "gold", y, radius=0.0036) for i, y in enumerate(np.arange(-0.135, -0.29, -0.04))]
    parts.append(body.chain("yoke", "gold", drop=0.112, span_deg=76.0, radius=0.0022, offset=0.0012))
    parts.append(body.chain("necklace", "gold", drop=0.07, span_deg=52.0, radius=0.0017, offset=0.003))
    parts.append(body.button("pendant", "gem", 0.012 - 0.07 - 0.007, radius=0.0075, offset=0.003))
    parts.append(hair_cap(face, HAIRLINE, hair_thickness).moved(head_centre))
    parts.append(head_cloth(face, body, head_centre, name="shawl", material="shawl", window=window, offset=offset, el_low=-32.0,
                            wrap_deg=128.0, hem_y=-0.22, flare=0.12, fold_amp=0.006, fold_n=11, converge_deg=14.0, clearance=0.009,
                            cols=128, rows_head=34, rows_hang=20, seed=0.7))
    return parts


CHARACTER = Character("layan", FACE, BodySpec(), MATERIALS, outfit,
                      notes="An invented character. Attire: kaftan with a draped shawl.")

if __name__ == "__main__":
    from avatarlib.blender_io import main

    main(CHARACTER)
