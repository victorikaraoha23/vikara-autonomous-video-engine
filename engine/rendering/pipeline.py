from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from engine.animation.scene_spec import BlenderScene, Scene, VideoSpec
from engine.animation.timeline import build_timeline, timeline_to_dict
from engine.observability.metrics import METRICS
from engine.rendering.blender_renderer import render_blender_scene
from engine.rendering.checkpoints import (
    JobCancelled,
    PipelineCheckpoint,
    scene_input_hash,
)
from engine.rendering.ffmpeg import (
    _sha256,
    burn_subtitles,
    concat_clips,
    extract_thumbnail,
    mux_audio,
    normalise_clip,
    probe,
)
from engine.animation.scene_spec import Scene
from engine.rendering.remotion_renderer import remotion_version, render_remotion_scene

logger = logging.getLogger(__name__)


def render_video_spec(
    spec: VideoSpec,
    output_dir: Path,
    checkpoint: PipelineCheckpoint | None = None,
    audio_path: Path | None = None,
    captions_path: Path | None = None,
    render_profile: str = "standard",
) -> dict:
    """Render a validated VideoSpec end-to-end: scenes -> normalised clips -> final MP4.

    With a checkpoint, completed scenes are reused across retries and the
    pipeline aborts promptly (JobCancelled) when cancellation is requested.
    With audio_path, the produced mix is muxed into the final MP4 at packaging.
    """
    timeline = build_timeline(spec)
    meta = {"width": spec.width, "height": spec.height, "fps": spec.fps}
    scenes_dir = output_dir / "scenes"
    normalised_dir = output_dir / "clips"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    normalised_dir.mkdir(parents=True, exist_ok=True)

    scene_outputs: dict[str, dict] = {}
    for scene, entry in zip(spec.scenes, timeline.entries):
        if checkpoint is not None and checkpoint.should_cancel():
            raise JobCancelled(f"Cancelled before {scene.scene_id}")
        raw_clip = scenes_dir / f"{scene.scene_id}.mp4"
        input_hash = scene_input_hash(scene, meta)
        if checkpoint is not None:
            reused = checkpoint.completed_scene(scene.scene_id, input_hash)
            if reused is not None and reused.exists():
                logger.info(
                    "Reusing completed scene checkpoint",
                    extra={"extra": {"scene_id": scene.scene_id}},
                )
                raw_clip = reused
                scene_outputs[scene.scene_id] = {
                    "renderer": "checkpoint",
                    "clip": str(raw_clip),
                }
                continue
        try:
            started = time.perf_counter()
            if isinstance(scene, BlenderScene):
                render_blender_scene(scene, entry, meta, raw_clip)
                renderer = "blender"
            elif isinstance(scene, Scene):
                render_remotion_scene(scene, entry, meta, raw_clip, profile=render_profile)
                renderer = f"remotion-{remotion_version()}"
            else:
                raise ValueError(f"Unsupported scene type: {type(scene).__name__}")
            METRICS.observe_render(renderer, time.perf_counter() - started)
        except Exception as exc:
            if checkpoint is not None:
                checkpoint.record_scene_failure(scene.scene_id, str(exc))
            raise
        scene_outputs[scene.scene_id] = {"renderer": renderer, "clip": str(raw_clip)}
        if checkpoint is not None:
            checkpoint.record_scene(scene.scene_id, input_hash, renderer, str(raw_clip))
        logger.info(
            "Scene rendered", extra={"extra": {"scene_id": scene.scene_id, "renderer": renderer}}
        )

    if checkpoint is not None and checkpoint.should_cancel():
        raise JobCancelled("Cancellation requested before final packaging")

    normalised: list[Path] = []
    for entry in timeline.entries:
        if checkpoint is not None and checkpoint.should_cancel():
            raise JobCancelled("Cancellation requested during packaging")
        raw_clip = Path(scene_outputs[entry.scene_id]["clip"])
        target = normalised_dir / f"{entry.scene_id}.mp4"
        if not target.exists():
            normalise_clip(raw_clip, target, spec.width, spec.height, spec.fps)
        normalised.append(target)

    if checkpoint is not None and checkpoint.should_cancel():
        raise JobCancelled("Cancellation requested before final assembly")
    final_path = output_dir / "final.mp4"
    concat_clips(normalised, final_path)
    audio_muxed = False
    if audio_path is not None and Path(audio_path).exists():
        muxed_path = output_dir / "final_muxed.mp4"
        mux_audio(final_path, Path(audio_path), muxed_path)
        muxed_path.replace(final_path)
        audio_muxed = True
    captions_burned_in = False
    if captions_path is not None and Path(captions_path).exists():
        captioned_path = output_dir / "final_captioned.mp4"
        burn_subtitles(final_path, Path(captions_path), captioned_path)
        captioned_path.replace(final_path)
        captions_burned_in = True
    thumbnail_path = output_dir / "thumbnail.jpg"
    extract_thumbnail(final_path, thumbnail_path, at_second=min(1.0, timeline.total_seconds / 2))
    probed = probe(final_path)

    result = {
        "output_file": str(final_path),
        "output_checksum": _sha256(final_path),
        "thumbnail": str(thumbnail_path),
        "renderer_version": "pipeline-1",
        "audio_muxed": audio_muxed,
        "captions_burned_in": captions_burned_in,
        "timeline": timeline_to_dict(timeline),
        "probed": {
            "duration_seconds": probed.duration_seconds,
            "width": probed.width,
            "height": probed.height,
            "fps": probed.fps,
            "video_codec": probed.video_codec,
            "has_audio": probed.has_audio,
            "pix_fmt": probed.pix_fmt,
        },
        "scenes": scene_outputs,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    return result
