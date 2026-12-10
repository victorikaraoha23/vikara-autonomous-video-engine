from __future__ import annotations

from api.app.schemas.jobs import CreateJobRequest


def test_new_jobs_default_to_production_quality_profile():
    request = CreateJobRequest(brief="Explain why people overthink.")
    assert request.quality_profile == "production"


def test_quality_profile_can_be_explicitly_downgraded_for_preview():
    request = CreateJobRequest(
        brief="Explain why people overthink.",
        quality_profile="preview",
    )
    assert request.quality_profile == "preview"


def test_direct_spec_can_include_narration_for_production():
    from engine.animation.scene_spec import VideoSpec

    spec = VideoSpec.model_validate({
        "width": 320,
        "height": 568,
        "fps": 30,
        "scenes": [{
            "type": "remotion_typography",
            "scene_id": "scene_001",
            "duration_seconds": 2,
            "title": "A short scene",
        }],
    })
    request = CreateJobRequest(
        spec=spec,
        narration_script="A narrated line for the scene.",
    )
    assert request.quality_profile == "production"
    assert request.narration_script == "A narrated line for the scene."
