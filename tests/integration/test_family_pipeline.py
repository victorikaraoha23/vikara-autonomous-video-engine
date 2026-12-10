"""Mixed-family rendering through the real pipeline (Remotion required)."""

from __future__ import annotations

from pathlib import Path

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.rendering.pipeline import render_video_spec
from engine.rendering.remotion_renderer import remotion_project_dir

REMOTION_INSTALLED = (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()
needs_remotion = pytest.mark.skipif(
    not REMOTION_INSTALLED, reason="Remotion node_modules not available"
)


@needs_remotion
def test_mixed_family_spec_renders_and_passes_probe(tmp_path: Path) -> None:
    spec = VideoSpec.model_validate(
        {
            "spec_version": "1",
            "title": "Family pipeline",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "cinematic_hook",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "headline": "Your brain predicts everything.",
                    "motif": "particles",
                    "transition_in": "mask_reveal",
                    "transition_out": "cut",
                },
                {
                    "type": "process_flow",
                    "scene_id": "scene_002",
                    "duration_seconds": 1.0,
                    "steps": ["Notice", "Rehearse", "Repeat"],
                    "loop": True,
                },
                {
                    "type": "quote_insight",
                    "scene_id": "scene_003",
                    "duration_seconds": 1.0,
                    "quote": "Name the loop to slow it.",
                    "kind": "insight",
                },
            ],
        }
    )
    result = render_video_spec(spec, tmp_path)
    manifest = (tmp_path / "manifest.json").exists()
    assert manifest
    assert result["probed"]["video_codec"] == "h264"
    assert result["probed"]["width"] == 320
    assert result["probed"]["height"] == 568
    assert result["probed"]["duration_seconds"] == pytest.approx(3.0, abs=0.2)
    renderers = {data["renderer"] for data in result["scenes"].values()}
    assert all(renderer.startswith("remotion-") for renderer in renderers)
