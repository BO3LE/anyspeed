"""Rashed: traditional Gulf tarab. White thobe, white ghutra with a black agal, dark bisht with gold trim.

Build:  /Applications/Blender.app/Contents/MacOS/Blender -b -t 1 --python assets/avatars/rashed.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np

from avatarlib.body import BodySpec
from avatarlib.character import Character, Material, face_materials
from avatarlib.face import Beard, FaceSpec
from avatarlib.geometry import smoothstep
from avatarlib.wear import band, head_cloth

FACE = FaceSpec(
    rx=0.100, ry=0.119, rz=0.109, jaw_taper=0.15, chin=0.06, cheek=0.02,
    nose_tip=0.125, nose_w=0.085, nose_len=0.095, bridge=0.04,
    mouth_a=0.20, lip_h=0.042,
    eye_rx=0.0175, eye_ry=0.0175, eye_tilt=1.0, lid_open=0.46,
    brow_h=0.0085, brow_th=0.0038, brow_arch=2.0, brow_tilt=-0.6,
    ears=False, beard=Beard(thickness=0.005, moustache=1.0, cheek_line=0.5),
)

MATERIALS = {
    **face_materials(skin="#C48E63", lips="#A46557", hair="#1E1714", iris="#4A2E1C"),
    "beard": Material("#1E1714", 0.8),
    "thobe": Material("#F6F3EC", 0.62),
    "thobe_trim": Material("#E7E1D5", 0.62),
    "button": Material("#EDE7DA", 0.3),
    "ghutra": Material("#FAF8F3", 0.7, two_sided=True),
    "agal": Material("#141110", 0.55),
    "bisht": Material("#2A211C", 0.66, two_sided=True),
    "gold": Material("#C9A24B", 0.34, metallic=0.75),
}


def _outside(az, el):
    """Degrees a direction lies outside the opening the ghutra leaves for the face (negative inside it)."""
    side = 57.0 - 7.0 * smoothstep(0.0, -40.0, el)
    return np.maximum(el - 30.0, np.abs(az) - side)


def window(az, el):
    return 1.0 - smoothstep(-4.0, 4.0, _outside(az, el))


def offset(az, el):
    """How far the cloth stands off the head: thin at its edge, fuller at the sides below the agal."""
    return 0.0055 + 0.0065 * smoothstep(0.0, 22.0, _outside(az, el)) + 0.006 * smoothstep(25.0, -25.0, el) * smoothstep(40.0, 85.0, np.abs(az))


def outfit(face, body, head_centre):
    parts = [body.torso("thobe", paint=lambda az, y: "thobe_trim" if abs(az) < 5.0 and y > -0.24 else None)]
    parts.append(body.collar("collar", "thobe", y=0.058, height=0.014, thickness=0.0045, gap_deg=7.0))
    parts += [body.button(f"button_{i}", "button", y, radius=0.0042) for i, y in enumerate((-0.02, -0.065, -0.11))]
    parts.append(head_cloth(face, body, head_centre, name="ghutra", material="ghutra", window=window, offset=offset, el_low=-30.0,
                            wrap_deg=124.0, hem_y=-0.15, flare=0.10, fold_amp=0.004, fold_n=9, clearance=0.024,
                            cols=128, rows_head=34, rows_hang=18))
    parts += [band(face, head_centre, f"agal_{i}", "agal", height=h, lift=offset, radius=0.0058) for i, h in enumerate((0.071, 0.0815))]
    parts.append(body.shell("bisht", "bisht", offset=0.012, open_deg=26.0, y_top=0.024, flare=0.006))
    parts += body.edge("bisht_trim", "gold", offset=0.012, open_deg=26.0, y_top=0.024, radius=0.0048)
    return parts


CHARACTER = Character("rashed", FACE, BodySpec(), MATERIALS, outfit,
                      notes="An invented character. Attire: thobe, ghutra and agal, bisht.")

if __name__ == "__main__":
    from avatarlib.blender_io import main

    main(CHARACTER)
