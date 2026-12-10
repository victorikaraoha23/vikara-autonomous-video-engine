from __future__ import annotations

import json

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.director.director import Director, DirectorError, DirectorOptions
from engine.director.storyboard import (
    ProductionPlan,
    StoryboardValidationError,
    extract_json,
    validate_plan,
)
from engine.orchestration.retry import PermanentJobError, should_retry
from tests.helpers import FakeProvider, plan_text, valid_plan


class TestExtractJson:
    def test_plain_json(self):
        assert extract_json('{"a": 1}') == {"a": 1}

    def test_fenced_json(self):
        text = "```json\n" + plan_text() + "\n```"
        raw = extract_json(text)
        assert raw["spec"]["scenes"][0]["scene_id"] == "scene_001"

    def test_prose_around_json(self):
        text = "Here is your storyboard:\n" + plan_text() + "\nHope this helps!"
        assert extract_json(text)["title"]

    def test_no_json_raises(self):
        with pytest.raises(StoryboardValidationError):
            extract_json("no structure here at all")

    def test_invalid_json_raises(self):
        with pytest.raises(StoryboardValidationError):
            extract_json('{"broken": [1, 2')

    def test_non_object_raises(self):
        with pytest.raises(StoryboardValidationError):
            extract_json("[1, 2, 3]")


class TestValidatePlan:
    def test_valid_plan(self):
        plan = validate_plan(valid_plan())
        assert isinstance(plan, ProductionPlan)
        assert isinstance(plan.spec, VideoSpec)
        assert len(plan.spec.scenes) == 2

    def test_missing_scenes_reports_readable_errors(self):
        broken = valid_plan()
        del broken["spec"]["scenes"]
        with pytest.raises(StoryboardValidationError) as excinfo:
            validate_plan(broken)
        assert any("spec.scenes" in error for error in excinfo.value.errors)

    def test_unknown_scene_type_rejected(self):
        broken = valid_plan()
        broken["spec"]["scenes"][0]["type"] = "generated_python"
        with pytest.raises(StoryboardValidationError):
            validate_plan(broken)

    def test_unsupported_fps_rejected(self):
        broken = valid_plan()
        broken["spec"]["fps"] = 45
        with pytest.raises(StoryboardValidationError):
            validate_plan(broken)


class TestDirector:
    def test_plan_from_brief(self):
        provider = FakeProvider([plan_text()])
        plan, response = Director(provider).plan_from_brief("A video about time dilation.")
        assert plan.title == "The Clock and the Black Hole"
        assert response.provider == "fake"
        system, prompt = provider.calls[0]
        assert "AI director" in system
        assert "A video about time dilation." in prompt

    def test_plan_from_script_preserves_script_in_prompt(self):
        provider = FakeProvider([plan_text()])
        script = "The clock ticks once. Then it ticks again, slower."
        Director(provider).plan_from_script(script)
        _, prompt = provider.calls[0]
        assert script in prompt
        assert "VERBATIM" in prompt

    def test_malformed_output_repaired_with_validation_errors(self):
        provider = FakeProvider([
            "not json at all",
            plan_text(),
        ])
        plan, _ = Director(provider).plan_from_brief("brief")
        assert plan.spec.scenes
        assert len(provider.calls) == 2
        repair_prompt = provider.calls[1][1]
        assert "No JSON object found" in repair_prompt
        assert "corrected JSON" in repair_prompt

    def test_invalid_schema_repaired(self):
        broken = valid_plan()
        broken["spec"]["fps"] = 45
        provider = FakeProvider([json.dumps(broken), plan_text()])
        plan, _ = Director(provider).plan_from_brief("brief")
        assert plan.spec.fps == 30
        assert "fps" in provider.calls[1][1]

    def test_repair_budget_exhausted_fails_permanently(self):
        provider = FakeProvider(["still not json", "also not json"])
        with pytest.raises(DirectorError, match="invalid storyboard"):
            Director(provider).plan_from_brief("brief")
        assert len(provider.calls) == 2

    def test_director_error_is_permanent_for_retries(self):
        assert issubclass(DirectorError, PermanentJobError)
        assert not should_retry(attempts=1, max_attempts=3, exc=DirectorError("bad"))

    def test_no_repair_when_disabled(self):
        provider = FakeProvider(["garbage"])
        with pytest.raises(DirectorError):
            Director(provider, repair_attempts=0).plan_from_brief("brief")
        assert len(provider.calls) == 1

    def test_plan_revision_includes_findings(self):
        provider = FakeProvider([plan_text()])
        previous = VideoSpec.model_validate(valid_plan()["spec"])
        plan, _ = Director(provider).plan_revision(previous, ["scene_002 is too dark"])
        _, prompt = provider.calls[0]
        assert "scene_002 is too dark" in prompt
        assert "scene_002" in prompt
        assert plan.spec.scenes

    def test_options_flow_into_prompt(self):
        provider = FakeProvider([plan_text()])
        options = DirectorOptions(width=1280, height=720, fps=25, target_seconds=15)
        Director(provider).plan_from_brief("brief", options)
        _, prompt = provider.calls[0]
        assert "1280x720" in prompt
        assert "25 fps" in prompt
        assert "15 seconds" in prompt
