"""Nova: R&B. A cloud of curls, gold hoops, a violet jacket over a high-neck top, a gold chain.

Build:  /Applications/Blender.app/Contents/MacOS/Blender -b -t 1 --python assets/avatars/nova.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np

from avatarlib.body import BodySpec
from avatarlib.character import Character, Material, face_materials
from avatarlib.face import FaceSpec
from avatarlib.wear import curls, hair_cap, hairline, hoop

FACE = FaceSpec(
    rx=0.097, ry=0.117, rz=0.107, jaw_taper=0.24, chin=0.05, cheek=0.04,
    nose_tip=0.095, nose_w=0.085, nose_len=0.07, bridge=0.015, nostril=0.036,
    mouth_a=0.20, lip_h=0.064, lower_lip=1.3, lip_out_u=0.0045, lip_out_l=0.0055,
    eye_rx=0.0205, eye_ry=0.021, eye_tilt=5.0, lid_open=0.60, lash=0.17,
    brow_el=11.5, brow_h=0.0056, brow_th=0.0028, brow_arch=4.5,
)

MATERIALS = {
    **face_materials(skin="#8A5A3C", lips="#8C3A49", hair="#16100E", iris="#3A2416"),
    "hair": Material("#16100E", 0.62),
    "top": Material("#1C1A22", 0.6),
    "jacket": Material("#6D4AD6", 0.48, two_sided=True),
    "jacket_trim": Material("#4A2FA3", 0.55),
    "gold": Material("#D2AC55", 0.3, metallic=0.8),
}

HAIRLINE = hairline([(0, 46), (28, 44), (48, 36), (62, 16), (71, -4), (79, 8), (88, 12), (97, 8), (108, -18), (150, -32), (180, -34)])


def hair_thickness(az, el):
    return 0.022 + 0.0 * (az + el)


def outfit(face, body, head_centre):
    parts = [body.torso("top")]
    parts.append(body.collar("high_neck", "top", y=0.062, height=0.02, thickness=0.004))
    parts.append(body.chain("chain", "gold", drop=0.095, span_deg=42.0, radius=0.0022, offset=0.003))
    parts.append(body.button("pendant", "gold", 0.012 - 0.095 - 0.006, radius=0.008, offset=0.003))
    parts.append(body.shell("jacket", "jacket", offset=0.013, open_deg=30.0, y_top=0.022, flare=0.004))
    parts += body.edge("jacket_trim", "jacket_trim", offset=0.013, open_deg=30.0, y_top=0.022, radius=0.006)
    parts.append(hair_cap(face, HAIRLINE, hair_thickness).moved(head_centre))
    parts += [p.moved(head_centre) for p in curls(face, HAIRLINE, "curl", "hair", count=80, radius=(0.022, 0.03), lift=0.03, seed=7, margin_deg=6.0)]
    for side in (1.0, -1.0):
        lobe = face.surface(side * 90.0, -19.0) + head_centre
        parts.append(hoop(f"hoop_{'l' if side > 0 else 'r'}", "gold", lobe + np.array([side * 0.004, -0.001, 0.0]), radius=0.021, turn_deg=side * 12.0))
    return parts


CHARACTER = Character("nova", FACE, BodySpec(), MATERIALS, outfit,
                      notes="An invented character. Attire: jacket over a high-neck top.")

if __name__ == "__main__":
    from avatarlib.blender_io import main

    main(CHARACTER)
