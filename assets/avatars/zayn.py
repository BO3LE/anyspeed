"""Zayn: modern pop. Swept-up hair, a cobalt bomber jacket over a white tee, a silver chain.

Build:  /Applications/Blender.app/Contents/MacOS/Blender -b -t 1 --python assets/avatars/zayn.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np

from avatarlib.body import BodySpec
from avatarlib.character import Character, Material, face_materials
from avatarlib.face import FaceSpec
from avatarlib.geometry import smoothstep
from avatarlib.wear import blobs, hair_cap, hairline

FACE = FaceSpec(
    rx=0.097, ry=0.118, rz=0.107, jaw_taper=0.22, chin=0.055,
    nose_tip=0.10, mouth_a=0.205,
    eye_tilt=3.0, lid_open=0.55,
    brow_h=0.0072, brow_arch=2.5, brow_tilt=0.4,
)

MATERIALS = {
    **face_materials(skin="#D7A27A", lips="#B8705D", hair="#241812", iris="#3D2A1E"),
    "hair": Material("#241812", 0.48),
    "tee": Material("#F3F1EB", 0.65),
    "jacket": Material("#2B59C3", 0.5, two_sided=True),
    "jacket_rib": Material("#16254A", 0.7),
    "silver": Material("#C9CED6", 0.28, metallic=0.85),
}

HAIRLINE = hairline([(0, 44), (28, 42), (48, 33), (62, 12), (71, -8), (79, 6), (88, 10), (97, 6), (108, -22), (150, -36), (180, -38)])


def hair_thickness(az, el):
    """Short at the sides, fuller on top, and rising towards the front."""
    front = np.exp(-((az / 40.0) ** 2))
    return 0.0038 + 0.012 * smoothstep(28.0, 60.0, el) + 0.013 * front * smoothstep(38.0, 62.0, el)


QUIFF = [
    (0.0, 60.0, 0.016, (0.048, 0.026, 0.040), (-18.0, 0.0, 0.0)),
    (-21.0, 57.0, 0.013, (0.031, 0.022, 0.038), (-14.0, -14.0, -8.0)),
    (21.0, 57.0, 0.013, (0.031, 0.022, 0.038), (-14.0, 14.0, 8.0)),
    (6.0, 74.0, 0.015, (0.042, 0.020, 0.046), (-6.0, 0.0, 4.0)),
]


def outfit(face, body, head_centre):
    parts = [body.torso("tee")]
    parts.append(body.collar("rib", "tee", y=0.047, height=0.006, thickness=0.0045))
    parts.append(body.chain("chain", "silver", drop=0.085, span_deg=40.0, radius=0.0024, offset=0.003))
    parts.append(body.shell("jacket", "jacket", offset=0.013, open_deg=24.0, y_top=0.026, flare=0.004))
    parts += body.edge("jacket_rib", "jacket_rib", offset=0.013, open_deg=24.0, y_top=0.026, radius=0.0075)
    parts.append(hair_cap(face, HAIRLINE, hair_thickness).moved(head_centre))
    parts += [p.moved(head_centre) for p in blobs(face, "quiff", "hair", QUIFF)]
    return parts


CHARACTER = Character("zayn", FACE, BodySpec(), MATERIALS, outfit,
                      notes="An invented character. Attire: bomber jacket and tee.")

if __name__ == "__main__":
    from avatarlib.blender_io import main

    main(CHARACTER)
