from __future__ import annotations

import json
import logging
from pathlib import Path

from engine.animation.scene_spec import BlenderScene, TypographyScene, VideoSpec
from engine.animation.timeline import build_timeline, timeline_to_dict
from engine.rendering.blender_renderer import render_blender_scene
from engine.rendering.ffmpeg import _sha256, concat_clips, extract_thumbnail, normalise_clip, probe
from engine.rendering.remotion_renderer import remotion_version, render_typography_scene

logger = logging.getLogger(__name__)


def render_video_spec(spec: VideoSpec, output_dir: Path) -> dict:
    """Render a validated VideoSpec end-to-end: scenes -> normalised clips -> final MP4."""
    timeline = build_timeline(spec)
    meta = {"width": spec.width, "height": spec.height, "fps": spec.fps}
    scenes_dir = output_dir / "scenes"
    normalised_dir = output_dir / "clips"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    normalised_dir.mkdir(parents=True, exist_ok=True)

    scene_outputs: dict[str, dict] = {}
    for scene, entry in zip(spec.scenes, timeline.entries):
        raw_clip = scenes_dir / f"{scene.scene_id}.mp4"
        if isinstance(scene, TypographyScene):
            render_typography_scene(scene, entry, meta, raw_clip)
            renderer = f"remotion-{remotion_version()}"
        elif isinstance(scene, BlenderScene):
            render_blender_scene(scene, entry, meta, raw_clip)
            renderer = "blender"
        else:
            raise RuntimeError(f"Unsupported scene type: {type(scene).__name__}")
        scene_outputs[scene.scene_id] = {"renderer": renderer, "clip": str(raw_clip)}
        logger.info(
            "Scene rendered", extra={"extra": {"scene_id": scene.scene_id, "renderer": renderer}}
        )

    normalised: list[Path] = []
    for entry in timeline.entries:
        raw_clip = Path(scene_outputs[entry.scene_id]["clip"])
        target = normalised_dir / f"{entry.scene_id}.mp4"
        normalise_clip(raw_clip, target, spec.width, spec.height, spec.fps)
        normalised.append(target)

    final_path = output_dir / "final.mp4"
    concat_clips(normalised, final_path)
    thumbnail_path = output_dir / "thumbnail.jpg"
    extract_thumbnail(final_path, thumbnail_path, at_second=min(1.0, timeline.total_seconds / 2))
    probed = probe(final_path)

    result = {
        "output_file": str(final_path),
        "output_checksum": _sha256(final_path),
        "thumbnail": str(thumbnail_path),
        "renderer_version": "pipeline-1",
        "timeline": timeline_to_dict(timeline),
        "probed": {
            "duration_seconds": probed.duration_seconds,
            "width": probed.width,
            "height": probed.height,
            "fps": probed.fps,
            "video_codec": probed.video_codec,
            "has_audio": probed.has_audio,
        },
        "scenes": scene_outputs,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    return result
