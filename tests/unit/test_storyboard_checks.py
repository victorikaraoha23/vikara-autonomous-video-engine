from __future__ import annotations

import json

import pytest

from engine.animation.families import CinematicHookScene, ShotPlan
from engine.animation.scene_spec import BlenderScene, TypographyScene
from engine.director.director import Director, DirectorError
from engine.director.storyboard import StoryboardValidationError, validate_plan
from engine.director.storyboard_check import (
    build_storyboard_document,
    storyboard_errors,
    storyboard_warnings,
)
from engine.director.understanding import NarrativeBeat
from tests.helpers import FakeProvider, plan_text, valid_plan


def _shot(**overrides) -> dict:
    shot = {"intent": "Isolation inside repetition", "shot_type": "close_up"}
    shot.update(overrides)
    return shot


def _scene(scene_id: str, family: str, **overrides) -> dict:
    scene = {
        "type": family,
        "scene_id": scene_id,
        "duration_seconds": 3.0,
    }
    if family == "cinematic_hook":
        scene["headline"] = f"Headline for {scene_id}."
        scene["motif"] = "orbit"
    elif family == "concept_diagram":
        scene["nodes"] = [
            {"id": "a", "label": "Cause", "role": "primary"},
            {"id": "b", "label": "Effect", "role": "secondary"},
        ]
        scene["edges"] = [{"from_node": "a", "to_node": "b"}]
    elif family == "process_flow":
        scene["steps"] = ["Notice the thought", "Feel worse", "Repeat"]
    elif family == "comparison":
        scene["left"] = {"label": "Thinking", "points": ["ends in a decision"]}
        scene["right"] = {"label": "Overthinking", "points": ["ends in exhaustion"]}
    elif family == "atmospheric_metaphor":
        scene["label"] = "A loop that never closes"
        scene["motif"] = "orbit"
    elif family == "quote_insight":
        scene["quote"] = "Relief opens new questions."
        scene["kind"] = "insight"
    elif family == "infographic":
        scene["metrics"] = [{"label": "Replays", "value": "5"}]
    scene.update(overrides)
    return scene


def _multi_scene_plan(scenes: list[dict], **plan_overrides) -> dict:
    script = " ".join(
        scene["narration"] for scene in scenes if scene.get("narration")
    )
    plan = valid_plan()
    plan["narration_script"] = script or plan["narration_script"]
    plan["spec"]["scenes"] = scenes
    plan.update(plan_overrides)
    return plan


class TestBeatRoles:
    @pytest.mark.parametrize(
        "role",
        [
            "hook", "curiosity", "context", "conflict", "escalation",
            "revelation", "explanation", "reflection", "resolution", "cta",
        ],
    )
    def test_canonical_roles_accepted(self, role: str):
        beat = NarrativeBeat(role=role, scene_ids=["scene_001"], purpose="Sets the stakes.")
        assert beat.role == role

    @pytest.mark.parametrize("role", ["development", "key_insight"])
    def test_legacy_roles_still_validate(self, role: str):
        assert NarrativeBeat(role=role, scene_ids=["scene_001"], purpose="Carried over.").role == role

    def test_unknown_role_rejected(self):
        with pytest.raises(ValueError, match="beat role must be one of"):
            NarrativeBeat(role="midpoint", scene_ids=["scene_001"], purpose="Invalid role.")


class TestShotPlan:
    def test_shot_plan_on_family_scene(self):
        scene = CinematicHookScene.model_validate(
            {
                "scene_id": "scene_001",
                "duration_seconds": 3.0,
                "headline": "You replay it again.",
                "shot": _shot(),
            }
        )
        assert scene.shot.shot_type == "close_up"
        assert scene.shot.camera_movement == "static"

    def test_intent_required(self):
        with pytest.raises(ValueError):
            ShotPlan.model_validate({})

    def test_invalid_shot_type_rejected(self):
        with pytest.raises(ValueError):
            ShotPlan.model_validate({"intent": "A mood.", "shot_type": "drone_flyover"})

    def test_invalid_camera_movement_rejected(self):
        with pytest.raises(ValueError):
            ShotPlan.model_validate({"intent": "A mood.", "camera_movement": "shake"})

    def test_shot_metadata_optional_for_stored_specs(self):
        scene = TypographyScene.model_validate(
            {"scene_id": "scene_001", "duration_seconds": 2.0, "title": "Legacy"}
        )
        assert scene.shot is None and scene.narration is None

    def test_fallback_family_on_blender_scene(self):
        scene = BlenderScene.model_validate(
            {
                "scene_id": "scene_002",
                "duration_seconds": 4.0,
                "visual_goal": "A clock drifting toward a black hole.",
                "objects": [{"asset_id": "clock"}],
                "fallback_family": "atmospheric_metaphor",
            }
        )
        assert scene.fallback_family == "atmospheric_metaphor"

    def test_fallback_family_rejected_on_2d_scene(self):
        with pytest.raises(ValueError, match="applies only to blender_3d"):
            CinematicHookScene.model_validate(
                {
                    "scene_id": "scene_001",
                    "duration_seconds": 3.0,
                    "headline": "You replay it again.",
                    "fallback_family": "process_flow",
                }
            )

    def test_invalid_fallback_family_rejected(self):
        with pytest.raises(ValueError):
            BlenderScene.model_validate(
                {
                    "scene_id": "scene_002",
                    "duration_seconds": 4.0,
                    "visual_goal": "A clock drifting toward a black hole.",
                    "objects": [{"asset_id": "clock"}],
                    "fallback_family": "blender_3d",
                }
            )


class TestNarrationBinding:
    def test_exact_binding_passes(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", narration="Time behaves differently"),
                _scene("scene_002", "process_flow", narration="near a black hole."),
            ]
        )
        assert validate_plan(plan).narration_script.startswith("Time")

    def test_omitted_sentence_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", narration="Time behaves differently"),
                _scene("scene_002", "process_flow", narration="near a black hole."),
            ]
        )
        plan["narration_script"] = "Time behaves differently near a black hole. Extra sentence."
        with pytest.raises(StoryboardValidationError, match="reconstruct"):
            validate_plan(plan)

    def test_reordered_binding_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", narration="near a black hole."),
                _scene("scene_002", "process_flow", narration="Time behaves differently"),
            ]
        )
        plan["narration_script"] = "Time behaves differently near a black hole."
        with pytest.raises(StoryboardValidationError, match="reconstruct"):
            validate_plan(plan)

    def test_partial_binding_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", narration="Time behaves differently"),
                _scene("scene_002", "process_flow"),
            ]
        )
        with pytest.raises(StoryboardValidationError, match="unbound scenes"):
            validate_plan(plan)

    def test_blank_binding_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        plan["spec"]["scenes"][0]["narration"] = "   "
        with pytest.raises(StoryboardValidationError):
            validate_plan(plan)

    def test_unbound_plan_still_validates(self):
        assert validate_plan(valid_plan()) is not None


class TestStructuralRules:
    def test_scene_missing_from_beats_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        plan["beats"] = [
            {"role": "hook", "scene_ids": ["scene_001"], "purpose": "Grab attention fast."}
        ]
        with pytest.raises(StoryboardValidationError, match="scene_002"):
            validate_plan(plan)

    def test_beat_covering_scene_twice_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        plan["beats"] = [
            {
                "role": "hook",
                "scene_ids": ["scene_001", "scene_001", "scene_002"],
                "purpose": "Grab attention fast.",
            }
        ]
        with pytest.raises(StoryboardValidationError, match="more than once"):
            validate_plan(plan)

    def test_beat_with_unknown_scene_rejected(self):
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        plan["beats"] = [
            {
                "role": "hook",
                "scene_ids": ["scene_001", "scene_002", "scene_009"],
                "purpose": "Grab attention fast.",
            }
        ]
        with pytest.raises(StoryboardValidationError, match="unknown scene ids"):
            validate_plan(plan)

    def test_five_consecutive_same_shot_types_rejected(self):
        families = [
            "cinematic_hook",
            "process_flow",
            "comparison",
            "atmospheric_metaphor",
            "infographic",
        ]
        scenes = [
            _scene(f"scene_00{i}", family, shot=_shot())
            for i, family in enumerate(families, start=1)
        ]
        plan = _multi_scene_plan(scenes)
        with pytest.raises(
            StoryboardValidationError, match="consecutive scenes use shot_type"
        ):
            validate_plan(plan)

    def test_varied_shot_types_pass(self):
        scenes = [
            _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
            _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
        ]
        assert storyboard_errors(validate_plan(_multi_scene_plan(scenes))) == []

    def test_narration_that_cannot_fit_rejected(self):
        long_text = " ".join(["word"] * 60)
        plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", narration=long_text),
                _scene("scene_002", "process_flow", narration="near a black hole."),
            ]
        )
        with pytest.raises(StoryboardValidationError, match="bound narration needs about"):
            validate_plan(plan)

    def test_fitting_narration_passes(self):
        plan = _multi_scene_plan(
            [
                _scene(
                    "scene_001",
                    "cinematic_hook",
                    narration="Time behaves differently",
                ),
                _scene("scene_002", "process_flow", narration="near a black hole."),
            ]
        )
        assert storyboard_errors(validate_plan(plan)) == []


class TestStoryboardWarnings:
    def test_missing_shots_warned(self):
        legacy_plan = valid_plan()
        for scene in legacy_plan["spec"]["scenes"]:
            scene.pop("shot", None)
        plan = validate_plan(legacy_plan)
        warnings = storyboard_warnings(plan)
        assert any("no shot plan" in warning for warning in warnings)

    def test_blender_without_fallback_warned(self):
        plan = validate_plan(valid_plan())
        warnings = storyboard_warnings(plan)
        assert any("fallback_family" in warning for warning in warnings)

    def test_unbound_narration_warned(self):
        plan = validate_plan(valid_plan())
        warnings = storyboard_warnings(plan)
        assert any("duration weighting" in warning for warning in warnings)

    def test_duration_drift_warned(self):
        plan = validate_plan(valid_plan())
        warnings = storyboard_warnings(plan, target_seconds=100.0)
        assert any("drifts" in warning for warning in warnings)

    def test_fully_specced_plan_has_no_warnings(self):
        plan_dict = _multi_scene_plan(
            [
                _scene(
                    "scene_001",
                    "cinematic_hook",
                    narration="Time behaves differently",
                    shot=_shot(),
                ),
                _scene(
                    "scene_002",
                    "process_flow",
                    narration="near a black hole.",
                    shot=_shot(shot_type="wide"),
                ),
            ]
        )
        plan = validate_plan(plan_dict)
        assert storyboard_warnings(plan, target_seconds=6.0) == []


class TestStoryboardDocument:
    def test_document_structure(self):
        plan_dict = _multi_scene_plan(
            [
                _scene(
                    "scene_001",
                    "cinematic_hook",
                    narration="Time behaves differently",
                    shot=_shot(),
                ),
                _scene(
                    "scene_002",
                    "process_flow",
                    narration="near a black hole.",
                    shot=_shot(shot_type="wide"),
                ),
            ]
        )
        plan_dict["beats"] = [
            {
                "role": "hook",
                "scene_ids": ["scene_001", "scene_002"],
                "purpose": "Grab attention fast.",
            }
        ]
        document = build_storyboard_document(validate_plan(plan_dict))
        assert document["valid"] is True
        assert document["scene_count"] == 2
        assert document["scenes"][0]["rendering_backend"] == "remotion"
        assert document["scenes"][0]["shot"]["intent"] == "Isolation inside repetition"
        assert document["scenes"][0]["beats"][0]["role"] == "hook"
        assert document["scenes"][1]["rendering_backend"] == "remotion"
        assert document["beats"][0]["role"] == "hook"

    def test_document_reports_warnings(self):
        document = build_storyboard_document(validate_plan(valid_plan()))
        assert document["valid"] is True
        assert document["warnings"]
        assert document["scenes"][1]["rendering_backend"] == "blender"
        assert document["scenes"][1]["fallback_family"] is None


class TestDirectorRepairLoop:
    def test_structural_violation_triggers_repair_then_permanent_failure(self):
        bad_plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        bad_plan["beats"] = [
            {"role": "hook", "scene_ids": ["scene_001"], "purpose": "Grab attention fast."}
        ]
        provider = FakeProvider([json.dumps(bad_plan), json.dumps(bad_plan)])
        with pytest.raises(DirectorError, match="scene_002"):
            Director(provider).plan_from_brief("A video about overthinking.")
        assert len(provider.calls) == 2

    def test_structural_violation_repaired_on_second_response(self):
        bad_plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        bad_plan["beats"] = [
            {"role": "hook", "scene_ids": ["scene_001"], "purpose": "Grab attention fast."}
        ]
        good_plan = _multi_scene_plan(
            [
                _scene("scene_001", "cinematic_hook", shot=_shot(shot_type="establishing")),
                _scene("scene_002", "process_flow", shot=_shot(shot_type="close_up")),
            ]
        )
        good_plan["beats"] = [
            {
                "role": "hook",
                "scene_ids": ["scene_001", "scene_002"],
                "purpose": "Grab attention fast.",
            }
        ]
        provider = FakeProvider([json.dumps(bad_plan), json.dumps(good_plan)])
        plan, _ = Director(provider).plan_from_brief("A video about overthinking.")
        assert plan.beats[0].scene_ids == ["scene_001", "scene_002"]


def test_plan_text_fixture_still_validates():
    assert validate_plan(valid_plan()) is not None
    assert json.loads(plan_text())["title"]
