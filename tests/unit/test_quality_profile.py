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
