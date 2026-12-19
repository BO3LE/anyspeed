"""Zayn: modern pop. A quiff over faded sides, a cobalt bomber jacket over a white tee, a silver chain.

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
from avatarlib.wear import hair_cap, hairline

FACE = FaceSpec(
    rx=0.097, ry=0.118, rz=0.107, jaw_taper=0.22, chin=0.055,
    nose_tip=0.10, mouth_a=0.205,
    eye_tilt=3.0, lid_open=0.74,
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
    """A fade at the sides and back, and a quiff: the front stands up and sweeps back, a little to one side."""
    top = smoothstep(20.0, 50.0, el)
    front = np.exp(-(((az - 9.0) / 52.0) ** 2))
    quiff = 0.027 * front * smoothstep(38.0, 55.0, el) * (1 - 0.6 * smoothstep(58.0, 88.0, el))
    strands = 0.0026 * np.sin(np.radians(az * 6.0 + el * 2.5)) * top * (0.35 + front) * (1 - smoothstep(66.0, 84.0, el))
    return 0.0036 + 0.015 * top + quiff + strands


def outfit(face, body, head_centre):
    parts = [body.torso("tee")]
    parts.append(body.collar("rib", "tee", y=0.047, height=0.006, thickness=0.0045))
    parts.append(body.chain("chain", "silver", drop=0.085, span_deg=40.0, radius=0.0024, offset=0.003))
    parts.append(body.shell("jacket", "jacket", offset=0.013, open_deg=24.0, y_top=0.026, flare=0.004))
    parts += body.edge("jacket_rib", "jacket_rib", offset=0.013, open_deg=24.0, y_top=0.026, radius=0.0075)
    parts.append(hair_cap(face, HAIRLINE, hair_thickness, rows=40, cols=112, ramp_deg=8.0).moved(head_centre))
    return parts


CHARACTER = Character("zayn", FACE, BodySpec(), MATERIALS, outfit,
                      notes="An invented character. Attire: bomber jacket and tee.")

if __name__ == "__main__":
    from avatarlib.blender_io import main

    main(CHARACTER)
