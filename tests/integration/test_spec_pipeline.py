from __future__ import annotations

from pathlib import Path

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.rendering.blender_renderer import blender_available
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
BLENDER_READY = blender_available()
FFMPEG_READY = _ffmpeg_available()

needs_mixed_renderers = pytest.mark.skipif(
    not (REMOTION_INSTALLED and BLENDER_READY and FFMPEG_READY),
    reason="Mixed 2D/3D render requires Remotion, Blender, and ffmpeg",
)
needs_2d_renderers = pytest.mark.skipif(
    not (REMOTION_INSTALLED and FFMPEG_READY),
    reason="Typography render requires Remotion and ffmpeg",
)


def _mixed_spec(width: int = 320, height: int = 568) -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "Mixed 2D/3D",
            "width": width,
            "height": height,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Opening title",
                    "animation": "fade_up",
                    "background": "gradient",
                },
                {
                    "type": "blender_3d",
                    "scene_id": "scene_002",
                    "duration_seconds": 1.0,
                    "visual_goal": "A spinning torus knot",
                    "objects": [
                        {
                            "asset_id": "knot",
                            "geometry": "torus_knot",
                            "color": "#ff8c1a",
                            "spin": "clockwise",
                        }
                    ],
                    "camera": {"movement": "dolly_in", "start_distance": 8.0, "end_distance": 6.0},
                    "render": {"engine": "BLENDER_WORKBENCH", "samples": 1},
                },
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_003",
                    "duration_seconds": 1.0,
                    "title": "Closing line.",
                    "animation": "typewriter",
                    "background": "dark",
                },
            ],
        }
    )


@needs_mixed_renderers
def test_mixed_2d_3d_pipeline_produces_valid_media(tmp_path: Path):
    result = render_video_spec(_mixed_spec(), tmp_path)

    final = Path(result["output_file"])
    assert final.exists() and final.stat().st_size > 0

    probed = result["probed"]
    assert probed["video_codec"] == "h264"
    assert (probed["width"], probed["height"]) == (320, 568)
    assert probed["fps"] == pytest.approx(30.0)
    assert 2.7 <= probed["duration_seconds"] <= 3.3

    timeline = result["timeline"]
    assert timeline["total_frames"] == 90
    assert [s["scene_type"] for s in timeline["scenes"]] == [
        "remotion_typography", "blender_3d", "remotion_typography",
    ]
    assert result["scenes"]["scene_002"]["renderer"] == "blender"

    thumbnail = Path(result["thumbnail"])
    assert thumbnail.exists() and thumbnail.stat().st_size > 0

    manifest = tmp_path / "manifest.json"
    assert manifest.exists()


@needs_2d_renderers
def test_typography_only_pipeline(tmp_path: Path):
    spec = VideoSpec.model_validate(
        {
            "title": "Typography only",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Only Remotion.",
                }
            ],
        }
    )
    result = render_video_spec(spec, tmp_path)
    assert 0.7 <= result["probed"]["duration_seconds"] <= 1.3
    assert result["probed"]["video_codec"] == "h264"



@pytest.mark.parametrize(
    "template",
    ["thought_loop", "neural_network", "maze", "time_perception"],
)
@needs_mixed_renderers
def test_psychological_blender_templates_render(template: str, tmp_path: Path):
    spec = VideoSpec.model_validate(
        {
            "title": f"Blender template: {template}",
            "width": 320,
            "height": 568,
            "fps": 24,
            "scenes": [
                {
                    "type": "blender_3d",
                    "scene_id": "scene_001",
                    "duration_seconds": 0.25,
                    "template": template,
                    "visual_goal": f"Render the {template} psychological metaphor.",
                    "objects": [
                        {
                            "asset_id": "hero",
                            "geometry": "icosphere",
                            "color_role": "accent_primary",
                        }
                    ],
                    "render": {"engine": "BLENDER_WORKBENCH", "samples": 1},
                }
            ],
        }
    )
    result = render_video_spec(spec, tmp_path)
    output = Path(result["output_file"])
    assert output.exists() and output.stat().st_size > 0
    assert result["probed"]["video_codec"] == "h264"
