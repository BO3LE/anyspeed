"""The only module that needs Blender: turns assembled parts into objects, a rig and a GLB file.

Run through a persona script:  Blender -b --python assets/avatars/rashed.py -- [--out DIR] [--blend]
"""
from __future__ import annotations

import pathlib
import sys

import bpy
import numpy as np

from .character import BONES, Character, assemble, summary
from .geometry import Part

REPO = pathlib.Path(__file__).resolve().parents[3]
MODEL_DIR = REPO / "apps" / "web" / "public" / "models" / "personas"


def to_blender(v: np.ndarray) -> np.ndarray:
    """Model space (+Y up, +Z front) to Blender's (+Z up, -Y front). The exporter turns it back."""
    return np.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=-1)


def _linear(hex_color: str) -> tuple[float, float, float, float]:
    h = hex_color.lstrip("#")
    srgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb) + (1.0,)


def make_material(name: str, spec) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:                                   # newer versions always use nodes
        pass
    tree = mat.node_tree
    bsdf = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None) or tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    color = _linear(spec.color)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = spec.roughness
    bsdf.inputs["Metallic"].default_value = spec.metallic
    if spec.emission > 0:
        bsdf.inputs["Emission Color"].default_value = color
        bsdf.inputs["Emission Strength"].default_value = spec.emission
    mat.use_backface_culling = not spec.two_sided
    mat.diffuse_color = color
    return mat


def make_object(part: Part, materials: dict[str, bpy.types.Material], collection) -> bpy.types.Object:
    faces, mats = [], []
    for face, mat in zip(part.faces.tolist(), part.materials()):
        ring = list(dict.fromkeys(face))                # a triangle is stored as a quad with a repeated corner
        if len(ring) >= 3:
            faces.append(ring)
            mats.append(mat)
    mesh = bpy.data.meshes.new(part.name)
    mesh.from_pydata(to_blender(part.verts).tolist(), [], faces)
    slots = sorted(set(mats))
    for m in slots:
        mesh.materials.append(materials[m])
    mesh.polygons.foreach_set("material_index", [slots.index(m) for m in mats])
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    if mesh.validate(verbose=False):
        raise RuntimeError(f"{part.name}: Blender had to repair the mesh; the generator made invalid geometry")
    obj = bpy.data.objects.new(part.name, mesh)
    collection.objects.link(obj)
    if part.keys:
        obj.shape_key_add(name="Basis", from_mix=False)
        for name, pos in part.keys.items():
            key = obj.shape_key_add(name=name, from_mix=False)
            key.data.foreach_set("co", to_blender(pos).ravel())
            key.value = 0.0                             # Blender starts a new key at 1; the model must rest with none applied
    for bone, weights in part.weights.items():
        group = obj.vertex_groups.new(name=bone)
        for value in np.unique(np.round(weights, 3)):
            if value > 0:
                group.add(np.flatnonzero(np.round(weights, 3) == value).tolist(), float(value), "REPLACE")
    return obj


def make_rig(collection) -> bpy.types.Object:
    data = bpy.data.armatures.new("Rig")
    rig = bpy.data.objects.new("Rig", data)
    collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, parent, head, tail in BONES:
        bone = data.edit_bones.new(name)
        bone.head = to_blender(np.array([head]))[0]
        bone.tail = to_blender(np.array([tail]))[0]
        if parent:
            bone.parent = data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def build_scene(character: Character) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    collection = bpy.context.scene.collection
    parts = assemble(character)
    materials = {name: make_material(f"{character.id}_{name}", spec) for name, spec in character.materials.items()}
    rig = make_rig(collection)
    for part in parts.values():
        obj = make_object(part, materials, collection)
        obj.parent = rig
        modifier = obj.modifiers.new("Armature", "ARMATURE")
        modifier.object = rig
    return summary(parts)


def export_glb(path: pathlib.Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wanted = dict(
        filepath=str(path), export_format="GLB", use_selection=False, export_apply=False, export_yup=True,
        export_normals=True, export_texcoords=False, export_tangents=False, export_materials="EXPORT",
        export_morph=True, export_morph_normal=True, export_morph_tangent=False, export_try_sparse_sk=True,
        export_try_omit_sparse_sk=False, export_skins=True, export_all_influences=False, export_def_bones=False,
        export_animations=False, export_cameras=False, export_lights=False, export_extras=False,
        export_vertex_color="NONE", export_image_format="NONE",
    )
    known = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    skipped = sorted(set(wanted) - known)
    if skipped:
        print("exporter does not know:", skipped)
    bpy.ops.export_scene.gltf(**{k: v for k, v in wanted.items() if k in known})


def main(character: Character) -> None:
    """Entry point of a persona script run by Blender."""
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    out_dir = pathlib.Path(args[args.index("--out") + 1]) if "--out" in args else MODEL_DIR
    info = build_scene(character)
    target = out_dir / f"{character.id}.glb"
    export_glb(target)
    if "--blend" in args:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / f"{character.id}.blend"))
    for name, row in info.items():
        print(f"{character.id}/{name}: {row['vertices']} vertices, {row['faces']} faces, {row['keys']} shape keys, materials {row['materials']}")
    print(f"wrote {target} ({target.stat().st_size / 1e6:.2f} MB)")
