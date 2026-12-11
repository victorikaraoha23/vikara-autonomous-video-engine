from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path

from engine.animation.scene_spec import BlenderScene
from engine.animation.timeline import TimelineEntry
from engine.config import get_settings
from engine.creative.brand import load_brand
from engine.rendering.ffmpeg import _tool_paths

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
    brand = load_brand("loop_lore", "1")
    palette = {
        name: token["hex"]
        for name, token in brand.palette.model_dump().items()
        if isinstance(token, dict) and "hex" in token
    }
    spec_payload = {
        "width": spec_meta["width"],
        "height": spec_meta["height"],
        "fps": spec_meta["fps"],
        "palette": palette,
        "scene": {
            **scene.model_dump(),
            "duration_frames": entry.duration_frames,
        },
    }
    spec_path = output_path.parent / f"{scene.scene_id}_spec.json"
    spec_path.write_text(json.dumps(spec_payload), encoding="utf-8")

    frames_dir = output_path.parent / f"{scene.scene_id}_frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    command = [
        binary, "-b", "-noaudio",
        "-P", str(BLENDER_SCRIPT),
        "--", str(spec_path), str(frames_dir),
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
    if result.returncode != 0:
        detail = (result.stderr or result.stdout)[-5000:]
        raise RuntimeError(f"Blender render failed for {scene.scene_id}: {detail}")

    # Blender builds may emit frame sequences starting at 0 or 1. Discover
    # the actual sequence instead of assuming a fixed first-frame index.
    frame_files = sorted(frames_dir.glob("frame_*.png"))
    if len(frame_files) != entry.duration_frames:
        detail = (result.stderr or result.stdout)[-3000:]
        raise RuntimeError(
            f"Blender produced {len(frame_files)} of {entry.duration_frames} expected "
            f"frames for {scene.scene_id}; output: {detail}"
        )
    try:
        first_frame = int(frame_files[0].stem.rsplit("_", 1)[1])
        frame_numbers = [int(path.stem.rsplit("_", 1)[1]) for path in frame_files]
    except (IndexError, ValueError) as exc:
        raise RuntimeError(f"Unexpected Blender frame filename for {scene.scene_id}") from exc
    expected_numbers = list(range(first_frame, first_frame + entry.duration_frames))
    if frame_numbers != expected_numbers:
        raise RuntimeError(
            f"Blender frame sequence is incomplete for {scene.scene_id}: {frame_numbers[:5]}"
        )

    ffmpeg, _ = _tool_paths()
    encode = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(spec_meta["fps"]), "-start_number", str(first_frame),
        "-i", str(frames_dir / "frame_%04d.png"),
        "-frames:v", str(entry.duration_frames),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output_path),
    ]
    encoded = subprocess.run(
        encode, capture_output=True, text=True,
        timeout=timeout or settings.render_timeout_seconds,
    )
    if encoded.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
        detail = (encoded.stderr or encoded.stdout)[-5000:]
        raise RuntimeError(f"FFmpeg encoding failed for {scene.scene_id}: {detail}")
    return output_path


def _render_env() -> dict:
    import os

    env = dict(os.environ)
    settings = get_settings()
    extra_dirs = [
        str(Path(__file__).resolve().parents[2] / "blender" / "lib"),
        str(
            Path(__file__).resolve().parents[2]
            / "remotion"
            / ".chrome-libs"
        ),
    ]
    if settings.renderer_lib_path:
        extra_dirs.append(settings.renderer_lib_path)
    extra_dirs = [d for d in extra_dirs if Path(d).exists()]
    if extra_dirs:
        existing = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = ":".join([*extra_dirs, existing]) if existing else ":".join(extra_dirs)
    if settings.fontconfig_path and "FONTCONFIG_PATH" not in env:
        env["FONTCONFIG_PATH"] = settings.fontconfig_path
    return env
