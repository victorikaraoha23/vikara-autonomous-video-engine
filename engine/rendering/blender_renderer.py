from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path

from engine.animation.scene_spec import BlenderScene
from engine.animation.timeline import TimelineEntry
from engine.config import get_settings

logger = logging.getLogger(__name__)

BLENDER_SCRIPT = Path(__file__).resolve().parents[2] / "blender" / "scripts" / "build_and_render.py"


def blender_binary() -> str | None:
    configured = get_settings().blender_path
    if configured:
        return configured if Path(configured).exists() else None
    return shutil.which("blender")


def blender_available() -> bool:
    return blender_binary() is not None


def render_blender_scene(
    scene: BlenderScene,
    entry: TimelineEntry,
    spec_meta: dict,
    output_path: Path,
    timeout: int | None = None,
) -> Path:
    """Render one validated Blender scene to an H.264 MP4 clip."""
    binary = blender_binary()
    if binary is None:
        raise RuntimeError(
            "Blender binary not found; set VIKARA_BLENDER_PATH to a headless Blender build"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    spec_payload = {
        "width": spec_meta["width"],
        "height": spec_meta["height"],
        "fps": spec_meta["fps"],
        "scene": {
            **scene.model_dump(),
            "duration_frames": entry.duration_frames,
        },
    }
    spec_path = output_path.parent / f"{scene.scene_id}_spec.json"
    spec_path.write_text(json.dumps(spec_payload), encoding="utf-8")

    command = [
        binary, "-b", "-noaudio",
        "-P", str(BLENDER_SCRIPT),
        "--", str(spec_path), str(output_path),
    ]
    logger.info(
        "Rendering Blender scene",
        extra={"extra": {"scene_id": scene.scene_id, "frames": entry.duration_frames}},
    )
    settings = get_settings()
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout or settings.render_timeout_seconds,
        env=_render_env(),
    )
    if result.returncode != 0 or not output_path.exists():
        detail = (result.stderr or result.stdout)[-5000:]
        raise RuntimeError(f"Blender render failed for {scene.scene_id}: {detail}")
    return output_path


def _render_env() -> dict:
    import os

    env = dict(os.environ)
    settings = get_settings()
    extra_dirs = [str(Path(__file__).resolve().parents[2] / "blender" / "lib")]
    if settings.renderer_lib_path:
        extra_dirs.append(settings.renderer_lib_path)
    extra_dirs = [d for d in extra_dirs if Path(d).exists()]
    if extra_dirs:
        existing = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = ":".join([*extra_dirs, existing]) if existing else ":".join(extra_dirs)
    if settings.fontconfig_path and "FONTCONFIG_PATH" not in env:
        env["FONTCONFIG_PATH"] = settings.fontconfig_path
    return env
