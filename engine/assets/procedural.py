"""Procedural asset generators: trusted templates, no generated code.

Geometry assets are built by the trusted Blender template
(blender/scripts/build_asset.py); backgrounds are rendered stills via
ffmpeg's gradients source. Both are deterministic given their inputs.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from engine.config import get_settings
from engine.rendering.blender_renderer import _render_env, blender_binary
from engine.rendering.ffmpeg import _tool_paths

logger = logging.getLogger(__name__)

ASSET_SCRIPT = Path(__file__).resolve().parents[2] / "blender" / "scripts" / "build_asset.py"

GRADIENT_STOPS = {
    "dark": ("#101014", "#1c1c24"),
    "light": ("#f5f5f0", "#d8d8e0"),
    "gradient": ("#2b1055", "#7597de"),
}


def build_blender_geometry(key: dict, output: Path) -> Path:
    """Build one geometry .blend via the trusted template."""
    binary = blender_binary()
    if binary is None:
        raise RuntimeError(
            "Blender binary not found; set VIKARA_BLENDER_PATH to a headless Blender build"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    # Blender can leave an existing placeholder untouched after an overwrite prompt.
    output.unlink(missing_ok=True)
    payload = {
        "asset_id": key["asset_id"],
        "geometry": key["geometry"],
        "color": key["color"],
        "scale": key["scale"],
    }
    payload_path = output.parent / f"{output.stem}_payload.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    command = [
        binary, "-b", "-noaudio",
        "-P", str(ASSET_SCRIPT),
        "--", str(payload_path), str(output),
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=get_settings().render_timeout_seconds,
        env=_render_env(),
    )
    if result.returncode != 0 or not output.exists():
        detail = (result.stderr or result.stdout)[-5000:]
        raise RuntimeError(f"Blender asset build failed for {key['asset_id']}: {detail}")
    return output


def build_gradient_background(key: dict, output: Path) -> Path:
    """Render one gradient still PNG via ffmpeg's gradients source."""
    ffmpeg, _ = _tool_paths()
    output.parent.mkdir(parents=True, exist_ok=True)
    style = key["style"]
    c0, c1 = GRADIENT_STOPS.get(style, GRADIENT_STOPS["gradient"])
    command = [
        ffmpeg, "-y",
        "-f", "lavfi",
        "-i", (
            f"gradients=s={key['width']}x{key['height']}"
            f":c0={c0}:c1={c1}:x0=0:y0=0:x1={key['width']}:y1={key['height']}"
        ),
        "-frames:v", "1",
        str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode != 0 or not output.exists():
        detail = (result.stderr or result.stdout)[-2000:]
        raise RuntimeError(f"Background asset build failed ({style}): {detail}")
    return output
