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
from mathutils import Vector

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


def resolve_brand_color(role: str, palette: dict[str, str], fallback: str) -> tuple[float, float, float, float]:
    """Resolve a semantic brand role; never trust arbitrary scene hex values."""
    value = palette.get(role, fallback)
    return hex_to_rgba(value)



def brand_material(name: str, role: str, palette: dict[str, str]):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = resolve_brand_color(role, palette, "#df1377")
    bsdf.inputs["Metallic"].default_value = 0.35
    bsdf.inputs["Roughness"].default_value = 0.28
    return material


def apply_material(obj, material) -> None:
    obj.data.materials.append(material)


def animate_spin(obj, end_frame: int, turns: float = 1.0) -> None:
    obj.rotation_euler.z = 0.0
    obj.keyframe_insert("rotation_euler", frame=0)
    obj.rotation_euler.z = math.tau * turns
    obj.keyframe_insert("rotation_euler", frame=end_frame)


def build_template_geometry(scene_spec: dict, palette: dict[str, str], end_frame: int) -> None:
    """Build only trusted, parameter-bounded psychological 3D motifs."""
    template = scene_spec["template"]
    roles = [
        obj.get("color_role", "accent_primary")
        for obj in scene_spec.get("objects", [])
    ]
    primary = roles[0] if roles else "accent_primary"
    secondary = roles[1] if len(roles) > 1 else "accent_secondary"
    cyan = "support_cyan"
    insight = "semantic_insight"

    if template == "abstract_object_animation":
        for obj_spec in scene_spec["objects"]:
            GEOMETRY_BUILDERS[obj_spec["geometry"]]()
            obj = bpy.context.active_object
            obj.name = obj_spec["asset_id"]
            obj.location = obj_spec["position"]
            obj.scale = (obj_spec["scale"],) * 3
            apply_material(obj, brand_material(f"mat_{obj.name}", obj_spec["color_role"], palette))
            if obj_spec["spin"] != "none":
                animate_spin(
                    obj,
                    end_frame,
                    1.0 if obj_spec["spin"] == "clockwise" else -1.0,
                )
        return

    if template == "thought_loop":
        bpy.ops.mesh.primitive_torus_add(major_radius=2.0, minor_radius=0.10)
        ring = bpy.context.active_object
        apply_material(ring, brand_material("thought_loop_ring", secondary, palette))
        animate_spin(ring, end_frame, 0.35)
        for index in range(4):
            angle = math.tau * index / 4
            bpy.ops.mesh.primitive_ico_sphere_add(
                subdivisions=2,
                radius=0.32,
                location=(2.0 * math.cos(angle), 2.0 * math.sin(angle), 0.0),
            )
            node = bpy.context.active_object
            apply_material(
                node,
                brand_material(f"thought_loop_node_{index}", primary if index % 2 == 0 else cyan, palette),
            )
            animate_spin(node, end_frame, 0.15)
        return

    if template == "neural_network":
        positions = []
        layer_x = (-2.2, 0.0, 2.2)
        layer_counts = (3, 4, 3)
        for layer_index, (x_pos, count) in enumerate(zip(layer_x, layer_counts)):
            layer = []
            for node_index in range(count):
                y_pos = (node_index - (count - 1) / 2) * 1.15
                location = (x_pos, y_pos, 0.0)
                bpy.ops.mesh.primitive_ico_sphere_add(
                    subdivisions=2, radius=0.24, location=location
                )
                node = bpy.context.active_object
                apply_material(
                    node,
                    brand_material(
                        f"neural_node_{layer_index}_{node_index}",
                        primary if layer_index == 1 else cyan,
                        palette,
                    ),
                )
                layer.append(location)
            positions.append(layer)
        for left_layer, right_layer in zip(positions, positions[1:]):
            for start in left_layer:
                for end in right_layer:
                    midpoint = tuple((a + b) / 2 for a, b in zip(start, end))
                    direction = Vector(end) - Vector(start)
                    bpy.ops.mesh.primitive_cylinder_add(
                        vertices=8, radius=0.025, depth=direction.length, location=midpoint
                    )
                    edge = bpy.context.active_object
                    edge.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
                    apply_material(edge, brand_material("neural_connection", secondary, palette))
        return

    if template == "maze":
        bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, -0.15))
        floor = bpy.context.active_object
        apply_material(floor, brand_material("maze_floor", "background_charcoal", palette))
        # Fixed, authored layout: the model chooses the metaphor, never a code path.
        walls = [
            (-2, -1), (-2, 0), (-2, 1), (-1, 1), (0, 1),
            (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1),
            (-1, 0), (0, 0), (2, 1), (2, 0),
        ]
        for index, (x_pos, y_pos) in enumerate(walls):
            bpy.ops.mesh.primitive_cube_add(
                size=1.0, location=(x_pos, y_pos, 0.35)
            )
            wall = bpy.context.active_object
            wall.scale = (0.46, 0.46, 0.7)
            apply_material(
                wall,
                brand_material(
                    f"maze_wall_{index}",
                    insight if index in (0, len(walls) - 1) else primary,
                    palette,
                ),
            )
        return

    if template == "time_perception":
        bpy.ops.mesh.primitive_torus_add(major_radius=1.8, minor_radius=0.10)
        dial = bpy.context.active_object
        apply_material(dial, brand_material("time_dial", secondary, palette))
        for index in range(12):
            angle = math.tau * index / 12
            bpy.ops.mesh.primitive_cube_add(
                size=0.16,
                location=(1.8 * math.sin(angle), 1.8 * math.cos(angle), 0.0),
            )
            marker = bpy.context.active_object
            marker.scale = (0.8, 0.8, 1.8)
            apply_material(marker, brand_material(f"clock_marker_{index}", cyan, palette))
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=24, radius=0.055, depth=1.25, location=(0.0, 0.55, 0.12)
        )
        minute_hand = bpy.context.active_object
        apply_material(minute_hand, brand_material("clock_minute_hand", primary, palette))
        animate_spin(minute_hand, end_frame, -1.0)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=24, radius=0.09, depth=0.85, location=(0.0, 0.38, 0.22)
        )
        hour_hand = bpy.context.active_object
        apply_material(hour_hand, brand_material("clock_hour_hand", insight, palette))
        animate_spin(hour_hand, end_frame, -0.12)
        return

    raise ValueError(f"Unsupported Blender template: {template}")


def build_scene(
    scene_spec: dict, width: int, height: int, fps: int, palette: dict[str, str]
) -> None:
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
    bg.inputs[0].default_value = resolve_brand_color(scene_spec["background_role"], palette, "#0b0b10")
    preset = LIGHT_PRESETS[scene_spec["lighting"]["preset"]]
    bg.inputs[1].default_value = preset["world"]

    build_template_geometry(scene_spec, palette, sc.frame_end)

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
        payload["scene"], payload["width"], payload["height"], payload["fps"],
        payload.get("palette", {}),
    )
    configure_render(payload["scene"])
    frames_dir.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(frames_dir / "frame_")
    bpy.ops.render.render(animation=True)
    print(f"RENDER_OK {frames_dir}")


if __name__ == "__main__":
    main()
