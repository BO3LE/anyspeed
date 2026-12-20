"""Putting a character together: the face that moves, the outfit that does not, the bones and the materials."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .body import Body, BodySpec
from .face import Face, FaceSpec, resolve_arc_keys, shape_key_names
from .geometry import Part, merge

HEAD_CENTRE = np.array([0.0, 0.182, 0.014])       # the middle of the skull, above the base of the neck
#: Bones as (name, parent, head, tail) in model space. Each stands exactly upright, so its own axes are the
#: model's axes and a player can turn it with plain X (nod), Y (turn) and Z (tilt) angles. The Head turns
#: about a point just under the ears; the Neck about the base of the neck.
BONES = (
    ("Chest", None, (0.0, -0.44, 0.0), (0.0, -0.20, 0.0)),
    ("Neck", "Chest", (0.0, 0.01, -0.016), (0.0, 0.08, -0.016)),
    ("Head", "Neck", (0.0, 0.125, -0.002), (0.0, 0.25, -0.002)),
)


@dataclass
class Material:
    color: str                       # sRGB hex
    roughness: float = 0.7
    metallic: float = 0.0
    emission: float = 0.0            # strength of a glow in the material's own colour
    two_sided: bool = False


@dataclass
class Character:
    id: str
    face: FaceSpec
    body: BodySpec
    materials: dict[str, Material]
    #: Builds everything that is not the face: hair, headwear, clothes, jewellery. Parts in model space.
    outfit: Callable[[Face, Body, np.ndarray], list[Part]]
    lash_material: str = "lash"
    notes: str = ""
    extra: dict = field(default_factory=dict)


def face_materials(*, skin: str, lips: str, hair: str, iris: str, mouth: str = "#4A161C", tongue: str = "#C2636A") -> dict[str, Material]:
    """The materials every face uses. ``hair`` colours the brows; lashes are always near-black."""
    return {
        "skin": Material(skin, 0.56), "lips": Material(lips, 0.4), "mouth": Material(mouth, 0.85), "teeth": Material("#F5F0E6", 0.3),
        "tongue": Material(tongue, 0.5), "eye_white": Material("#F8F5EF", 0.22), "iris": Material(iris, 0.28), "pupil": Material("#0D0A09", 0.2),
        "glint": Material("#FFFFFF", 0.2, emission=1.0), "lash": Material("#15100E", 0.6), "brow": Material(hair, 0.75),
    }


def bootstrap(script: str) -> None:
    """Make ``avatarlib`` importable from a persona script, however it was started."""
    import pathlib
    import sys

    here = str(pathlib.Path(script).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)


def assemble(character: Character) -> dict[str, Part]:
    """The character as two meshes: ``Face`` carries every shape key, ``Outfit`` has none."""
    face = Face(character.face)
    body = Body(character.body)
    names = shape_key_names()
    face_part = merge("Face", [p.moved(HEAD_CENTRE) for p in face.build(character.lash_material)], names)
    resolve_arc_keys(face_part)
    outfit = [body.neck(HEAD_CENTRE)] + character.outfit(face, body, HEAD_CENTRE)
    outfit_part = merge("Outfit", outfit)
    used = set(face_part.materials()) | set(outfit_part.materials())
    missing = used - set(character.materials)
    if missing:
        raise ValueError(f"{character.id}: no material defined for {sorted(missing)}")
    return {"Face": face_part, "Outfit": outfit_part}


def summary(parts: dict[str, Part]) -> dict:
    """Numbers worth checking before a model is exported."""
    out = {}
    for name, p in parts.items():
        lo, hi = p.verts.min(axis=0), p.verts.max(axis=0)
        moved = {k: int(np.sum(np.linalg.norm(v - p.verts, axis=1) > 1e-6)) for k, v in p.keys.items()}
        reach = {k: round(float(np.max(np.linalg.norm(v - p.verts, axis=1))) * 1000, 2) for k, v in p.keys.items()}
        out[name] = {"vertices": len(p.verts), "faces": len(p.faces), "min": lo.round(3).tolist(), "max": hi.round(3).tolist(),
                     "materials": sorted(set(p.materials())), "keys": len(p.keys), "moved_vertices": moved, "reach_mm": reach}
    return out
