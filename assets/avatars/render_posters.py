"""Render a still of each persona from its exported .glb, for the picker thumbnails and for review.

It imports the file the website ships, so the picture shows the model as delivered. Cycles on the CPU,
so it works without a display. This is heavier than the build: do not run it while the machine is
reserved for something else (docs/STUDIO_CONTRACT.md, section 8).

    /Applications/Blender.app/Contents/MacOS/Blender -b -t 4 --python assets/avatars/render_posters.py -- [options] [persona ...]

    --out DIR        where to write (default apps/web/public/stage/posters)
    --size WxH       pixels (default 480x600)
    --samples N      Cycles samples (default 96)
    --yaw DEG        turn the camera round the character; positive shows the character's left side (default 14)
    --pitch DEG      raise the camera (default 4)
    --target Y       height the camera looks at, metres above the neck base (default 0.155: the face)
    --half H         half the height in view, metres (default 0.19: head and shoulders)
    --halfw W        half the width that must stay in view, metres (default 0.15)
    --keys a=1,b=.5  shape keys to set, e.g. viseme_aa=1,browInnerUp=0.6 (default: half a smile; "none" for the rest face)
    --format webp|png  (default webp)
    --suffix TEXT    added to the file name
"""
import json
import math
import pathlib
import sys

import bpy
from mathutils import Vector

ROOT = pathlib.Path(__file__).resolve().parents[2]
PERSONAS = ["rashed", "layan", "zayn", "nova"]


def options() -> dict:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"out": str(ROOT / "apps/web/public/stage/posters"), "size": "480x600", "samples": "96", "yaw": "14", "pitch": "3",
            "target": "0.155", "half": "0.19", "halfw": "0.15", "keys": "mouthSmileLeft=0.5,mouthSmileRight=0.5", "format": "webp", "suffix": "", "personas": []}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            opts["personas"].append(argv[i])
            i += 1
    opts["personas"] = opts["personas"] or PERSONAS
    return opts


def linear(hex_color: str) -> tuple[float, float, float]:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    h = hex_color.lstrip("#")
    return tuple(channel(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def area_light(name: str, position, energy: float, size: float, color=(1.0, 1.0, 1.0)) -> None:
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.size = size
    data.color = color
    light = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(light)
    light.location = position
    # Point it at the face. The character faces -Y in Blender; up is +Z.
    light.rotation_euler = (Vector((0.0, 0.0, 0.16)) - Vector(position)).to_track_quat("-Z", "Y").to_euler()


def render(persona: str, opts: dict) -> pathlib.Path:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(ROOT / f"apps/web/public/models/personas/{persona}.glb"))
    avatar = json.loads((ROOT / f"personas/{persona}/avatar.json").read_text())

    wanted = dict(pair.split("=") for pair in opts["keys"].split(",") if "=" in pair)
    for obj in scene.objects:
        if obj.type == "MESH" and obj.data.shape_keys:
            for name, value in wanted.items():
                if name in obj.data.shape_keys.key_blocks:
                    obj.data.shape_keys.key_blocks[name].value = float(value)

    width, height = (int(v) for v in opts["size"].split("x"))
    target = Vector((0.0, 0.0, float(opts["target"])))
    fov = math.radians(26.0)
    distance = max(float(opts["half"]), float(opts["halfw"]) * height / width) / math.tan(fov / 2)
    yaw, pitch = math.radians(float(opts["yaw"])), math.radians(float(opts["pitch"]))
    camera_data = bpy.data.cameras.new("Camera")
    camera_data.sensor_fit = "VERTICAL"
    camera_data.angle = fov
    camera_data.clip_start, camera_data.clip_end = 0.05, 20.0
    camera = bpy.data.objects.new("Camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = target + Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch))) * distance
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera

    glow = linear(avatar["colors"]["glow"])
    area_light("Key", (0.7, -1.6, 0.9), 95.0, 1.1, (1.0, 0.95, 0.88))
    area_light("Fill", (-1.5, -1.0, 0.3), 26.0, 1.6, (0.86, 0.9, 1.0))
    area_light("RimLeft", (-0.8, 1.5, 0.9), 120.0, 0.7, glow)
    area_light("RimRight", (1.2, 1.2, 0.4), 60.0, 0.7, glow)
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.33, 0.36, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    scene.world = world

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(opts["samples"])
    scene.cycles.use_denoising = True
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = width, height, 100
    for transform in ("Khronos PBR Neutral", "Standard"):
        try:
            scene.view_settings.view_transform = transform
            break
        except TypeError:
            continue
    scene.render.image_settings.file_format = "WEBP" if opts["format"] == "webp" else "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    if opts["format"] == "webp":
        scene.render.image_settings.quality = 86
    out = pathlib.Path(opts["out"]) / f"{persona}{opts['suffix']}.{opts['format']}"
    out.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    return out


def main() -> None:
    opts = options()
    for persona in opts["personas"]:
        path = render(persona, opts)
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path} ({path.stat().st_size / 1000:.0f} kB)")


main()
