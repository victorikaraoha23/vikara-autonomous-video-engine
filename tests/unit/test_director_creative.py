"""Director creative-reasoning tests: understanding, narrative, composition rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from engine.animation.scene_spec import VideoSpec
from engine.director.prompts import FAMILY_CONTRACT, UNDERSTANDING_CONTRACT, brief_plan_prompt, PromptContext
from engine.director.storyboard import ProductionPlan, StoryboardValidationError, validate_plan
from engine.director.understanding import ContentUnderstanding, NarrativeBeat, NarrativeStructure
from tests.helpers import valid_plan


def understanding_payload() -> dict:
    return {
        "subject": "Why people overthink",
        "thesis": "Overthinking is a protection loop, not a personality flaw.",
        "audience": "Curious adults who feel stuck in their heads",
        "takeaways": ["Overthinking is a loop", "Name it to slow it"],
        "emotional_arc": ["curiosity", "tension", "relief"],
        "claims_to_verify": ["Humans have ~6000 thoughts per day"],
    }


def narrative_payload() -> dict:
    return {
        "hook": "Your brain treats every thought like a threat.",
        "context": "The loop begins with uncertainty.",
        "development": ["Rehearsal feels productive", "It is not"],
        "key_insight": "Naming the loop breaks its spell.",
        "resolution": "One clear decision beats a hundred rehearsals.",
        "cta": None,
    }


def beats_payload() -> list[dict]:
    return [
        {
            "role": "hook",
            "scene_ids": ["scene_001"],
            "purpose": "Grab attention with the loop metaphor",
        },
        {
            "role": "key_insight",
            "scene_ids": ["scene_002"],
            "purpose": "Deliver the naming insight",
        },
    ]


def enriched_plan(**overrides) -> dict:
    plan = valid_plan()
    plan["content_understanding"] = understanding_payload()
    plan["narrative"] = narrative_payload()
    plan["beats"] = beats_payload()
    plan.update(overrides)
    return plan


class TestUnderstanding:
    def test_valid(self):
        model = ContentUnderstanding.model_validate(understanding_payload())
        assert model.takeaways == ["Overthinking is a loop", "Name it to slow it"]

    def test_blank_takeaway_rejected(self):
        payload = understanding_payload()
        payload["takeaways"] = ["A", "  "]
        with pytest.raises(ValidationError, match="blank"):
            ContentUnderstanding.model_validate(payload)

    def test_duplicate_takeaways_rejected(self):
        payload = understanding_payload()
        payload["takeaways"] = ["Same", "Same"]
        with pytest.raises(ValidationError, match="unique"):
            ContentUnderstanding.model_validate(payload)

    def test_single_beat_arc_rejected(self):
        payload = understanding_payload()
        payload["emotional_arc"] = ["calm"]
        with pytest.raises(ValidationError):
            ContentUnderstanding.model_validate(payload)


class TestNarrative:
    def test_valid(self):
        model = NarrativeStructure.model_validate(narrative_payload())
        assert model.cta is None

    def test_development_blank_rejected(self):
        payload = narrative_payload()
        payload["development"] = ["ok", ""]
        with pytest.raises(ValidationError, match="blank"):
            NarrativeStructure.model_validate(payload)

    def test_beat_role_pattern(self):
        with pytest.raises(ValidationError):
            NarrativeBeat.model_validate(
                {"role": "Hook!", "scene_ids": ["scene_001"], "purpose": "grab attention"}
            )


class TestPlanCompositionRules:
    def test_enriched_plan_validates(self):
        plan = validate_plan(enriched_plan())
        assert plan.content_understanding is not None
        assert plan.narrative is not None
        assert plan.beats[0].role == "hook"

    def test_legacy_plan_without_reasoning_still_validates(self):
        plan = validate_plan(valid_plan())
        assert plan.content_understanding is None

    def test_three_consecutive_identical_families_rejected(self):
        plan = enriched_plan()
        plan["spec"]["scenes"] = [
            {
                "type": "atmospheric_metaphor",
                "scene_id": f"scene_{index:03d}",
                "duration_seconds": 2,
                "label": f"metaphor {index}",
                "motif": "waves",
            }
            for index in range(1, 4)
        ]
        with pytest.raises(StoryboardValidationError, match="same composition"):
            validate_plan(plan)

    def test_single_family_format_allows_uniform_scenes(self):
        plan = enriched_plan()
        plan["format"] = "history_documentary"
        plan["spec"]["scenes"] = [
            {
                "type": "atmospheric_metaphor",
                "scene_id": f"scene_{index:03d}",
                "duration_seconds": 2,
                "label": f"metaphor {index}",
                "motif": "waves",
            }
            for index in range(1, 5)
        ]
        assert validate_plan(plan).format == "history_documentary"

    def test_unknown_format_marker_does_not_exempt_streaks(self):
        plan = enriched_plan()
        plan["format"] = "cinematic_universe"
        plan["spec"]["scenes"] = [
            {
                "type": "atmospheric_metaphor",
                "scene_id": f"scene_{index:03d}",
                "duration_seconds": 2,
                "label": f"metaphor {index}",
                "motif": "waves",
            }
            for index in range(1, 4)
        ]
        with pytest.raises(StoryboardValidationError, match="same composition"):
            validate_plan(plan)

    def test_two_consecutive_identical_families_allowed(self):
        plan = enriched_plan()
        plan["spec"]["scenes"] = [
            {
                "type": "atmospheric_metaphor",
                "scene_id": "scene_001",
                "duration_seconds": 2,
                "label": "first",
                "motif": "waves",
            },
            {
                "type": "atmospheric_metaphor",
                "scene_id": "scene_002",
                "duration_seconds": 2,
                "label": "second",
                "motif": "orbit",
            },
        ]
        assert len(validate_plan(plan).spec.scenes) == 2

    def test_legacy_typography_streaks_allowed(self):
        plan = enriched_plan()
        plan["spec"]["scenes"] = [
            {
                "type": "remotion_typography",
                "scene_id": f"scene_{index:03d}",
                "duration_seconds": 2,
                "title": f"card {index}",
            }
            for index in range(1, 5)
        ]
        assert len(validate_plan(plan).spec.scenes) == 4


class TestVideoSpecHardening:
    def test_duplicate_scene_ids_rejected(self):
        with pytest.raises(ValidationError, match="unique"):
            VideoSpec.model_validate(
                {
                    "width": 1080,
                    "height": 1920,
                    "fps": 30,
                    "scenes": [
                        {"type": "remotion_typography", "scene_id": "scene_001", "duration_seconds": 2, "title": "A"},
                        {"type": "remotion_typography", "scene_id": "scene_001", "duration_seconds": 2, "title": "B"},
                    ],
                }
            )

    def test_total_duration_capped(self):
        with pytest.raises(ValidationError, match="exceeds"):
            VideoSpec.model_validate(
                {
                    "width": 1080,
                    "height": 1920,
                    "fps": 30,
                    "scenes": [
                        {
                            "type": "cinematic_hook",
                            "scene_id": f"scene_{index:03d}",
                            "duration_seconds": 55,
                            "headline": "a long stretch",
                        }
                        for index in range(1, 12)
                    ],
                }
            )


class TestPrompts:
    def test_brief_prompt_contains_family_contract(self):
        prompt = brief_plan_prompt("Why people overthink", PromptContext())
        assert "cinematic_hook" in prompt
        assert "content_understanding" in prompt
        assert "atmospheric_metaphor" in prompt

    def test_contracts_present(self):
        assert "transition_in" in FAMILY_CONTRACT
        assert "claims_to_verify" in UNDERSTANDING_CONTRACT

    def test_production_plan_rejects_empty_beat_scenes(self):
        plan = enriched_plan()
        plan["beats"][0]["scene_ids"] = []
        with pytest.raises(ValidationError):
            ProductionPlan.model_validate(plan)
