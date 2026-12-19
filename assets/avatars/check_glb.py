"""Read exported GLB files and check them against what the Stage needs. Standard library only.

    python assets/avatars/check_glb.py [--json] [file.glb ...]

With no files it checks apps/web/public/models/personas/*.glb. Exits non-zero if a check fails.
"""
from __future__ import annotations

import json
import pathlib
import struct
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
MODEL_DIR = REPO / "apps" / "web" / "public" / "models" / "personas"
MAX_BYTES = 5 * 1000 * 1000
VISEMES = ("sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "I", "O", "U")
REQUIRED_KEYS = tuple(f"viseme_{v}" for v in VISEMES) + (
    "eyeBlinkLeft", "eyeBlinkRight", "eyeWideLeft", "eyeWideRight", "eyeSquintLeft", "eyeSquintRight", "browInnerUp", "browDownLeft",
    "browDownRight", "browOuterUpLeft", "browOuterUpRight", "mouthSmileLeft", "mouthSmileRight", "jawOpen", "eyeBlinkLeft_arc", "eyeBlinkRight_arc")
REQUIRED_BONES = ("Chest", "Neck", "Head")


def read_glb(path: pathlib.Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise ValueError(f"{path}: not a glTF 2 binary file")
    offset, doc, blob = 12, None, b""
    while offset < length:
        size, kind = struct.unpack_from("<I4s", data, offset)
        chunk = data[offset + 8 : offset + 8 + size]
        if kind == b"JSON":
            doc = json.loads(chunk)
        elif kind == b"BIN\x00":
            blob = chunk
        offset += 8 + size
    if doc is None:
        raise ValueError(f"{path}: no JSON chunk")
    return doc, blob


def inspect(path: pathlib.Path) -> dict:
    doc, blob = read_glb(path)
    accessors = doc.get("accessors", [])
    report: dict = {"file": path.name, "bytes": path.stat().st_size, "json_bytes": len(json.dumps(doc)), "bin_bytes": len(blob), "problems": []}
    problems = report["problems"]
    if report["bytes"] >= MAX_BYTES:
        problems.append(f"{report['bytes']} bytes is over the 5 MB limit")
    report["images"] = len(doc.get("images", []))
    report["materials"] = len(doc.get("materials", []))
    report["animations"] = len(doc.get("animations", []))
    report["extensions"] = sorted(doc.get("extensionsUsed", []))
    if doc.get("extensionsRequired"):
        problems.append(f"needs extensions {doc['extensionsRequired']}: the Stage loads plain glTF only")

    nodes = doc.get("nodes", [])
    names = {n.get("name"): n for n in nodes}
    report["bones"] = {}
    for bone in REQUIRED_BONES:
        node = names.get(bone)
        if node is None:
            problems.append(f"bone {bone} is missing")
            continue
        rot = node.get("rotation", [0, 0, 0, 1])
        report["bones"][bone] = {"translation": [round(v, 4) for v in node.get("translation", [0, 0, 0])], "rotation": [round(v, 4) for v in rot]}
        if abs(abs(rot[3]) - 1.0) > 1e-4:
            problems.append(f"bone {bone} is not axis-aligned at rest ({rot})")
    report["skins"] = [len(s.get("joints", [])) for s in doc.get("skins", [])]

    report["meshes"] = []
    vertices = triangles = sparse = morph_accessors = 0
    for mesh in doc.get("meshes", []):
        target_names = mesh.get("extras", {}).get("targetNames", [])
        row = {"name": mesh.get("name"), "primitives": len(mesh["primitives"]), "targets": len(target_names)}
        if any(abs(w) > 1e-6 for w in mesh.get("weights", [])):
            problems.append(f"mesh {mesh.get('name')}: shape keys are applied at rest (default weights {sorted(set(mesh['weights']))})")
        for prim in mesh["primitives"]:
            vertices += accessors[prim["attributes"]["POSITION"]]["count"]
            triangles += accessors[prim["indices"]]["count"] // 3 if "indices" in prim else 0
            if "JOINTS_0" not in prim["attributes"]:
                problems.append(f"mesh {mesh.get('name')}: a primitive is not skinned")
            for target in prim.get("targets", []):
                for index in target.values():
                    morph_accessors += 1
                    sparse += 1 if "sparse" in accessors[index] else 0
            if prim.get("targets") and len(prim["targets"]) != len(target_names):
                problems.append(f"mesh {mesh.get('name')}: {len(prim['targets'])} targets but {len(target_names)} names")
        if target_names:
            missing = [k for k in REQUIRED_KEYS if k not in target_names]
            if missing:
                problems.append(f"mesh {mesh.get('name')}: shape keys missing {missing}")
            row["target_names"] = target_names
        report["meshes"].append(row)
    if not any(m["targets"] for m in report["meshes"]):
        problems.append("no mesh has shape keys")
    report.update(vertices=vertices, triangles=triangles, morph_accessors=morph_accessors, sparse_morph_accessors=sparse)
    return report


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    files = [pathlib.Path(a) for a in argv if not a.startswith("--")] or sorted(MODEL_DIR.glob("*.glb"))
    if not files:
        print(f"no GLB files in {MODEL_DIR}")
        return 1
    reports = [inspect(f) for f in files]
    if as_json:
        print(json.dumps(reports, indent=2))
    else:
        for r in reports:
            meshes = ", ".join(f"{m['name']} ({m['primitives']} primitives, {m['targets']} shape keys)" for m in r["meshes"])
            print(f"{r['file']}: {r['bytes'] / 1e6:.2f} MB, {r['vertices']} vertices, {r['triangles']} triangles, {r['materials']} materials, "
                  f"{r['images']} images, {r['animations']} animations; {meshes}; bones {list(r['bones'])}; "
                  f"{r['sparse_morph_accessors']}/{r['morph_accessors']} morph accessors sparse")
            for p in r["problems"]:
                print(f"  PROBLEM: {p}")
    return 1 if any(r["problems"] for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
