from __future__ import annotations

import json

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.qa.creative import CreativeQaError, run_creative_review
from tests.helpers import FakeProvider


def _spec() -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "t",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Time bends.",
                    "background": "gradient",
                }
            ],
        }
    )


def _verdict(passed: bool, issue: str = "Scene lacks contrast") -> str:
    return json.dumps(
        {
            "passed": passed,
            "summary": "ok" if passed else "needs work",
            "findings": [] if passed else [
                {"scene_id": "scene_001", "severity": "major", "issue": issue}
            ],
        }
    )


def test_passing_review():
    provider = FakeProvider([_verdict(True)])
    review, response = run_creative_review(provider, _spec(), [])
    assert review.passed is True
    assert review.findings == []
    assert response.provider == "fake"


def test_failing_review_carries_findings():
    provider = FakeProvider([_verdict(False)])
    review, _ = run_creative_review(provider, _spec(), [
        {"scene_id": "scene_001", "text": "Time bends."}
    ])
    assert review.passed is False
    assert review.findings[0].scene_id == "scene_001"
    assert review.findings[0].severity == "major"


def test_prompt_includes_scenes_and_narration():
    provider = FakeProvider([_verdict(True)])
    run_creative_review(provider, _spec(), [
        {"scene_id": "scene_001", "text": "Time bends."}
    ])
    prompt = provider.calls[0][1]
    assert "scene_001" in prompt
    assert "Time bends." in prompt


def test_tolerates_fenced_json():
    fenced = "```json\n" + _verdict(True) + "\n```"
    provider = FakeProvider([fenced])
    review, _ = run_creative_review(provider, _spec(), [])
    assert review.passed is True


def test_inconsistent_verdict_is_reprompts_then_raises():
    bad = json.dumps({"passed": False, "summary": "meh", "findings": []})
    provider = FakeProvider([bad, bad])
    with pytest.raises(CreativeQaError, match="no parseable verdict"):
        run_creative_review(provider, _spec(), [])
    assert len(provider.calls) == 2


def test_garbage_output_raises_after_retries():
    provider = FakeProvider(["not json", "still not json"])
    with pytest.raises(CreativeQaError):
        run_creative_review(provider, _spec(), [])
    assert len(provider.calls) == 2
