"""Trusted Blender asset builder: procedural geometry library assets.

Executed headlessly: blender -b -noaudio -P build_asset.py -- <payload.json> <output.blend>
The payload is a validated asset key (geometry, color, scale, asset_id).
No user code is executed; everything is data-driven.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy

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


def build_asset(payload: dict) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    geometry = payload["geometry"]
    if geometry not in GEOMETRY_BUILDERS:
        raise ValueError(f"Unsupported geometry: {geometry}")
    GEOMETRY_BUILDERS[geometry]()
    obj = bpy.context.active_object
    obj.name = payload["asset_id"]
    obj.scale = (payload["scale"],) * 3
    material = bpy.data.materials.new(f"mat_{payload['asset_id']}")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(payload["color"])
    bsdf.inputs["Metallic"].default_value = 0.6
    bsdf.inputs["Roughness"].default_value = 0.25
    obj.data.materials.append(material)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :]
    payload_path, output_path = Path(argv[0]), Path(argv[1])
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    build_asset(payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path), check_existing=False)
    print(f"ASSET_OK {output_path}")


if __name__ == "__main__":
    main()
