"""Trusted Blender scene builder: abstract_object_animation template.

Executed headlessly: blender -b -P build_and_render.py -- <spec.json> <output.mp4>
The spec is a validated engine.animation.scene_spec.BlenderScene dump plus
delivery settings. No user code is executed; everything is data-driven.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy

LIGHT_PRESETS = {
    "studio_soft": {"rim_energy": 200.0, "fill_energy": 150.0, "world": 0.05},
    "cinematic_dark": {"rim_energy": 900.0, "fill_energy": 20.0, "world": 0.005},
    "bright_ambient": {"rim_energy": 300.0, "fill_energy": 500.0, "world": 0.15},
}

GEOMETRY_BUILDERS = {
    "torus_knot": lambda: bpy.ops.mesh.primitive_torus_add(
        major_radius=1.0, minor_radius=0.35
    ),
    "icosphere": lambda: bpy.ops.mesh.primitive_ico_sphere_add(radius=1.0),
    "cube": lambda: bpy.ops.mesh.primitive_cube_add(size=1.6),
    "cylinder": lambda: bpy.ops.mesh.primitive_cylinder_add(radius=0.8, depth=1.8),
}


def hex_to_rgba(hex_color: str) -> tuple[float, float, float, float]:
    value = hex_color.lstrip("#")
    return tuple(
        int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4)
    ) + (1.0,)


def build_scene(scene_spec: dict, width: int, height: int, fps: int) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.resolution_x = width
    sc.render.resolution_y = height
    sc.render.fps = fps
    sc.frame_start = 0
    sc.frame_end = scene_spec["duration_frames"] - 1

    world = bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = hex_to_rgba(scene_spec["background_color"])
    preset = LIGHT_PRESETS[scene_spec["lighting"]["preset"]]
    bg.inputs[1].default_value = preset["world"]

    for obj_spec in scene_spec["objects"]:
        GEOMETRY_BUILDERS[obj_spec["geometry"]]()
        obj = bpy.context.active_object
        obj.name = obj_spec["asset_id"]
        obj.location = obj_spec["position"]
        obj.scale = (obj_spec["scale"],) * 3
        material = bpy.data.materials.new(f"mat_{obj_spec['asset_id']}")
        material.use_nodes = True
        bsdf = material.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = hex_to_rgba(obj_spec["color"])
        bsdf.inputs["Metallic"].default_value = 0.6
        bsdf.inputs["Roughness"].default_value = 0.25
        obj.data.materials.append(material)
        if obj_spec["spin"] != "none":
            direction = 1.0 if obj_spec["spin"] == "clockwise" else -1.0
            obj.rotation_euler = (0.0, 0.0, 0.0)
            obj.keyframe_insert(
                "rotation_euler", frame=sc.frame_start
            )
            obj.rotation_euler.z = math.tau * direction
            obj.keyframe_insert(
                "rotation_euler", frame=sc.frame_end
            )

    key = bpy.data.lights.new("key", type="AREA")
    key.energy = scene_spec["lighting"]["key_light_energy"]
    key.size = 6.0
    key_obj = bpy.data.objects.new("key", key)
    key_obj.location = (4.0, -4.0, 6.0)
    key_obj.rotation_euler = (math.radians(45), 0.0, math.radians(45))
    sc.collection.objects.link(key_obj)

    rim = bpy.data.lights.new("rim", type="AREA")
    rim.energy = preset["rim_energy"]
    rim.size = 3.0
    rim_obj = bpy.data.objects.new("rim", rim)
    rim_obj.location = (-5.0, 3.0, 2.0)
    sc.collection.objects.link(rim_obj)

    fill = bpy.data.lights.new("fill", type="AREA")
    fill.energy = preset["fill_energy"]
    fill.size = 8.0
    fill_obj = bpy.data.objects.new("fill", fill)
    fill_obj.location = (0.0, -6.0, 1.0)
    sc.collection.objects.link(fill_obj)

    camera_data = bpy.data.cameras.new("camera")
    camera_data.lens = 50.0
    camera = bpy.data.objects.new("camera", camera_data)
    sc.collection.objects.link(camera)
    sc.camera = camera

    camera_spec = scene_spec["camera"]
    start_distance = camera_spec["start_distance"]
    end_distance = camera_spec["end_distance"]
    movement = camera_spec["movement"]
    start = sc.frame_start
    end = sc.frame_end
    if movement == "orbit":
        set_camera_orbit(camera, start, end, start_distance)
    else:
        set_camera_dolly(camera, start, end, start_distance, end_distance)


def set_camera_dolly(camera, start: int, end: int, start_distance: float, end_distance: float) -> None:
    def place(distance: float, frame: int) -> None:
        camera.location = (0.0, -distance, distance * 0.35)
        camera.rotation_euler = (math.radians(70), 0.0, 0.0)
        camera.keyframe_insert("location", frame=frame)

    place(start_distance, start)
    place(end_distance, end)


def set_camera_orbit(camera, start: int, end: int, distance: float) -> None:
    def place(angle: float, frame: int) -> None:
        camera.location = (
            distance * math.sin(angle),
            -distance * math.cos(angle),
            distance * 0.4,
        )
        camera.rotation_euler = (math.radians(68), 0.0, angle)
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_euler", frame=frame)

    place(0.0, start)
    place(math.radians(90.0), end)


def configure_render(scene_spec: dict) -> None:
    sc = bpy.context.scene
    render_settings = scene_spec["render"]
    # Render lossless PNG frames; FFmpeg performs the portable H.264 encode.
    # Blender builds without FFmpeg support can still render 3D scenes.
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    if render_settings["engine"] == "BLENDER_WORKBENCH":
        sc.render.engine = "BLENDER_WORKBENCH"
        return
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = render_settings["samples"]
    # Denoising is optional in Blender builds compiled without OpenImageDenoise.
    # Keep the render portable across Blender builds with different denoiser support.
    sc.cycles.use_denoising = False
    sc.render.threads_mode = "AUTO"


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :]
    spec_path, frames_dir = Path(argv[0]), Path(argv[1])
    payload = json.loads(spec_path.read_text(encoding="utf-8"))

    build_scene(
        payload["scene"], payload["width"], payload["height"], payload["fps"]
    )
    configure_render(payload["scene"])
    frames_dir.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(frames_dir / "frame_")
    bpy.ops.render.render(animation=True)
    print(f"RENDER_OK {frames_dir}")


if __name__ == "__main__":
    main()
