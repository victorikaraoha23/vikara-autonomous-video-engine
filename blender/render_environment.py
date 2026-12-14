import json
import math
import sys
from pathlib import Path

import bpy


def make_material(name, color, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = 0.82
    return mat


def block(name, location, dimensions, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    bevel = obj.modifiers.new("low_poly_edges", "BEVEL")
    bevel.width = 0.035
    bevel.segments = 1
    return obj


def build(props, output_path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    floor = make_material("concrete", (0.16, 0.18, 0.21))
    wall = make_material("painted_wall", (0.31, 0.34, 0.38))
    dark = make_material("dark_trim", (0.045, 0.055, 0.07))
    accent = make_material("muted_warning_red", (0.38, 0.07, 0.055))
    block("floor", (0, 0, -0.12), (5.5, 12, 0.24), floor)
    block("left_wall", (-2.7, 0, 1.6), (0.2, 12, 3.2), wall)
    block("right_wall", (2.7, 0, 1.6), (0.2, 12, 3.2), wall)
    block("far_wall", (0, 5.9, 1.6), (5.5, 0.2, 3.2), wall)
    block("ceiling_trim", (0, 0, 3.22), (5.5, 12, 0.12), dark)

    env = props["environment"]
    if env in {"apartment", "office", "motel"}:
        block("door", (-2.56, 2.4, 1.05), (0.07, 1.0, 2.1), dark)
        block("table", (1.4, 0.8, 0.42), (1.0, 0.8, 0.84), wall)
    elif env in {"subway", "plane"}:
        for y in (-3.0, 0.0, 3.0):
            block("bench", (1.75, y, 0.52), (1.3, 1.1, 0.72), accent)
    elif env in {"school", "hospital", "cabin"}:
        block("storage", (1.9, 2.1, 0.72), (0.7, 1.0, 1.44), dark)
    else:
        for y in (-4.5, -1.5, 1.5, 4.5):
            block("wall_panel", (-2.56, y, 1.6), (0.04, 1.1, 0.9), dark)

    light_colors = {
        "emergency_red": (1.0, 0.035, 0.02),
        "warm_practical": (1.0, 0.58, 0.28),
        "moonlight": (0.25, 0.42, 0.85),
        "cold_fluorescent": (0.55, 0.72, 1.0),
        "neutral": (0.85, 0.88, 1.0),
    }
    bpy.ops.object.light_add(type="AREA", location=(0, -1.0, 2.85))
    key = bpy.context.object
    key.data.energy = 1100
    key.data.shape = "RECTANGLE"
    key.data.size = 4.0
    key.data.color = light_colors[props["lighting"]]
    bpy.ops.object.camera_add(location=(0, -7.5, 2.0))
    camera = bpy.context.object
    camera.rotation_euler = (math.radians(78), 0, 0)
    camera.data.lens = 42
    bpy.context.scene.camera = camera

    frames = props["frames"]
    move = props["camera"]
    if move in {"push_in", "pull_out"}:
        camera.location.y = -7.5 if move == "push_in" else -6.2
        camera.keyframe_insert(data_path="location", frame=1)
        camera.location.y = -6.2 if move == "push_in" else -7.5
        camera.keyframe_insert(data_path="location", frame=frames)
    elif move in {"pan_left", "pan_right"}:
        camera.location.x = 0.25 if move == "pan_left" else -0.25
        camera.keyframe_insert(data_path="location", frame=1)
        camera.location.x = -0.25 if move == "pan_left" else 0.25
        camera.keyframe_insert(data_path="location", frame=frames)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.fps = props["fps"]
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.filepath = str(output_path.with_suffix(""))
    scene.view_settings.view_transform = "AgX"


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    props_path, output_path = map(Path, args)
    build(json.loads(props_path.read_text(encoding="utf-8")), output_path)
    bpy.ops.render.render(animation=True)
