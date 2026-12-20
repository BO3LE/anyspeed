"""Write personas/<id>/avatar.json for the built-in personas and the copy the website bundles.

    python3 assets/avatars/write_avatar_json.py            # write
    python3 assets/avatars/write_avatar_json.py --check    # exit 1 if a file on disk differs

The cast is read from the folders under personas/, not from a list in this file. A persona generated here
(one of AVATARS below) gets its avatar.json written; any other folder brings its own avatar.json, which is
copied into the bundle as it is. So a new character is a new folder with persona.json, avatar.json and a
model, followed by one run of this script.

Standard library only. The shape of avatar.json (schema anyspeed.persona.avatar/1) is described in docs/AVATARS.md.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
WEB_PUBLIC = pathlib.Path("apps") / "web" / "public"
WEB_COPY = pathlib.Path("apps") / "web" / "src" / "lib" / "stage" / "personas.json"
NOTE = "Copy of personas/*/persona.json and avatar.json. Written by assets/avatars/write_avatar_json.py; do not edit."

AVATARS = {
    "rashed": {
        "description": "Rashed, a stylised 3D character with a short dark beard, wearing a white thobe, a white ghutra held by a black agal, and a dark bisht edged in gold.",
        "colors": {"accent": "#C9A24B", "backdrop": "#2A211C", "glow": "#E9C98A"},
        "expression": {
            "preset": "composed",
            "brow_pitch": 0.55, "brow_energy": 0.12, "brow_furrow": 0.3,
            "eye_wide": 0.15, "eye_squint": 0.25, "lid_drop": 0.55,
            "head_nod": 0.03, "head_lift": 0.045, "head_sway": 0.035, "head_tilt": 0.03, "sway_hz": 0.16,
            "blink_every_s": [3.4, 5.8], "idle_smile": 0.15,
        },
    },
    "layan": {
        "description": "Layan, a stylised 3D character with dark centre-parted hair under a loosely draped cream shawl, wearing an emerald kaftan with gold embroidery and a gold necklace.",
        "colors": {"accent": "#12735A", "backdrop": "#0E3B30", "glow": "#7FD6B8"},
        "expression": {
            "preset": "tender",
            "brow_pitch": 0.9, "brow_energy": 0.2, "brow_furrow": 0.1,
            "eye_wide": 0.2, "eye_squint": 0.2, "lid_drop": 0.75,
            "head_nod": 0.025, "head_lift": 0.05, "head_sway": 0.04, "head_tilt": 0.075, "sway_hz": 0.2,
            "blink_every_s": [2.8, 5.0], "idle_smile": 0.25,
        },
    },
    "zayn": {
        "description": "Zayn, a stylised 3D character with swept-up dark hair, wearing a cobalt bomber jacket over a white tee and a silver chain.",
        "colors": {"accent": "#2B59C3", "backdrop": "#16254A", "glow": "#8FB0FF"},
        "expression": {
            "preset": "bright",
            "brow_pitch": 0.6, "brow_energy": 0.3, "brow_furrow": 0.15,
            "eye_wide": 0.6, "eye_squint": 0.15, "lid_drop": 0.15,
            "head_nod": 0.065, "head_lift": 0.03, "head_sway": 0.07, "head_tilt": 0.05, "sway_hz": 0.42,
            "blink_every_s": [2.4, 4.4], "idle_smile": 0.4,
        },
    },
    "nova": {
        "description": "Nova, a stylised 3D character with a cloud of dark curls and gold hoop earrings, wearing a violet jacket over a black high-neck top and a gold chain.",
        "colors": {"accent": "#6D4AD6", "backdrop": "#2A1D5C", "glow": "#B9A2FF"},
        "expression": {
            "preset": "smooth",
            "brow_pitch": 0.65, "brow_energy": 0.15, "brow_furrow": 0.2,
            "eye_wide": 0.25, "eye_squint": 0.45, "lid_drop": 0.45,
            "head_nod": 0.035, "head_lift": 0.04, "head_sway": 0.06, "head_tilt": 0.08, "sway_hz": 0.28,
            "blink_every_s": [2.8, 5.2], "idle_smile": 0.3,
        },
    },
}


def avatar(persona_id: str, repo: pathlib.Path = REPO) -> dict:
    spec = AVATARS[persona_id]
    poster = f"/stage/posters/{persona_id}.webp"
    return {
        "schema": "anyspeed.persona.avatar/1",
        "persona_id": persona_id,
        "model_url": f"/models/personas/{persona_id}.glb",
        "poster_url": poster if (repo / WEB_PUBLIC / poster.lstrip("/")).exists() else None,
        "description": spec["description"],
        "colors": spec["colors"],
        "expression": spec["expression"],
        "source": {"generator": f"assets/avatars/{persona_id}.py", "tool": "Blender (headless), procedural geometry", "third_party_assets": []},
    }


def dump(value: dict) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def build(repo: pathlib.Path = REPO) -> tuple[dict[pathlib.Path, str], list[str]]:
    """The files this script owns, as {path: text}, and the folders it had to leave out, with the reason."""
    wanted: dict[pathlib.Path, str] = {}
    bundle = []
    skipped = []
    root = repo / "personas"
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and (p / "persona.json").exists()):
        persona = json.loads((folder / "persona.json").read_text())
        persona_id = persona.get("id")
        if persona_id != folder.name:
            skipped.append(f"{folder.name}: persona.json is for \"{persona_id}\"")
        elif persona_id in AVATARS:
            data = avatar(persona_id, repo)
            wanted[folder / "avatar.json"] = dump(data)
            bundle.append({"persona": persona, "avatar": data})
        elif (folder / "avatar.json").exists():
            bundle.append({"persona": persona, "avatar": json.loads((folder / "avatar.json").read_text())})
        else:
            skipped.append(f"{folder.name}: no avatar.json yet")
    bundle.sort(key=lambda row: (row["persona"]["order"], row["persona"]["id"]))
    wanted[repo / WEB_COPY] = dump({"note": NOTE, "personas": bundle})
    return wanted, skipped


def main(argv: list[str]) -> int:
    check = "--check" in argv
    wanted, skipped = build(REPO)
    for line in skipped:
        print(f"left out {line}")
    stale = [str(path.relative_to(REPO)) for path, text in wanted.items() if not path.exists() or path.read_text() != text]
    if check:
        for path in stale:
            print(f"out of date: {path}")
        return 1 if stale else 0
    for path, text in wanted.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    print(f"wrote {len(wanted)} files ({len(stale)} changed)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
