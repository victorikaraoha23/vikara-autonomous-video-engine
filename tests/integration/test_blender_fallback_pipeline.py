from __future__ import annotations

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.rendering.ffmpeg import _tool_paths
from engine.rendering.pipeline import render_video_spec
from engine.rendering.remotion_renderer import remotion_project_dir


def _ffmpeg_available() -> bool:
    try:
        _tool_paths()
        return True
    except Exception:
        return False


REMOTION_INSTALLED = (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()
FFMPEG_READY = _ffmpeg_available()

needs_fallback_render = pytest.mark.skipif(
    not (REMOTION_INSTALLED and FFMPEG_READY),
    reason="Blender fallback render requires Remotion and ffmpeg",
)


def _fallback_spec() -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "Blender fallback",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "blender_3d",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "visual_goal": "A spinning torus knot",
                    "objects": [{"asset_id": "knot", "geometry": "torus_knot"}],
                    "fallback_family": "atmospheric_metaphor",
                    "fallback_scene": {
                        "type": "atmospheric_metaphor",
                        "scene_id": "scene_001",
                        "duration_seconds": 1.0,
                        "label": "The loop continues",
                        "motif": "orbit",
                    },
                }
            ],
        }
    )


@needs_fallback_render
def test_blender_failure_renders_declared_fallback(monkeypatch, tmp_path):
    def failing_blender(*args, **kwargs):
        raise RuntimeError("Blender binary exploded")

    monkeypatch.setattr(
        "engine.rendering.pipeline.render_blender_scene", failing_blender
    )
    result = render_video_spec(_fallback_spec(), tmp_path)
    scene_output = result["scenes"]["scene_001"]
    assert "blender-fallback" in scene_output["renderer"]
    assert scene_output["fallback_from"] == "blender_3d"
    assert "Blender binary exploded" in scene_output["fallback_reason"]
    assert result["probed"]["duration_seconds"] == pytest.approx(1.0, abs=0.2)


@needs_fallback_render
def test_blender_failure_without_fallback_fails_clearly(monkeypatch, tmp_path):
    def failing_blender(*args, **kwargs):
        raise RuntimeError("Blender binary exploded")

    monkeypatch.setattr(
        "engine.rendering.pipeline.render_blender_scene", failing_blender
    )
    monkeypatch.setattr("engine.rendering.pipeline.blender_available", lambda: True)
    spec = _fallback_spec().model_copy(
        update={
            "scenes": [
                scene.model_copy(update={"fallback_scene": None, "fallback_family": None})
                for scene in _fallback_spec().scenes
            ]
        }
    )
    with pytest.raises(RuntimeError, match="Blender binary exploded"):
        render_video_spec(spec, tmp_path)
