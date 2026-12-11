"""The Loop Lore pilot plan must satisfy every structural storytelling gate."""

from __future__ import annotations

import json
from pathlib import Path

from engine.director.storyboard import validate_plan
from engine.director.storyboard_check import (
    NARRATION_TEMPO_CEILING,
    SPEAKING_WORDS_PER_SECOND,
    storyboard_errors,
    storyboard_warnings,
)

PILOT_PLAN = Path(__file__).resolve().parents[2] / "examples" / "pilot_overthinking.plan.json"


def _load_plan():
    return validate_plan(json.loads(PILOT_PLAN.read_text(encoding="utf-8")))


def test_pilot_plan_passes_storyboard_gates() -> None:
    plan = _load_plan()
    assert storyboard_errors(plan) == []
    assert storyboard_warnings(plan, target_seconds=75) == []


def test_pilot_duration_is_within_pilot_target() -> None:
    plan = _load_plan()
    total = sum(scene.duration_seconds for scene in plan.spec.scenes)
    assert 60.0 <= total <= 90.0


def test_pilot_covers_all_ten_narrative_roles() -> None:
    plan = _load_plan()
    assert {beat.role for beat in plan.beats} == {
        "hook",
        "curiosity",
        "context",
        "conflict",
        "escalation",
        "revelation",
        "explanation",
        "reflection",
        "resolution",
        "cta",
    }


def test_pilot_narration_fits_scene_budgets() -> None:
    plan = _load_plan()
    for scene in plan.spec.scenes:
        if scene.narration is None:
            continue
        budget = (scene.duration_seconds - 0.2) * NARRATION_TEMPO_CEILING
        estimate = len(scene.narration.split()) / SPEAKING_WORDS_PER_SECOND
        assert estimate <= budget, scene.scene_id


def test_pilot_uses_the_full_visual_vocabulary() -> None:
    plan = _load_plan()
    types = {scene.type for scene in plan.spec.scenes}
    assert "character_scene" in types
    assert "environment_scene" in types
    assert "blender_3d" in types
    assert "concept_diagram" in types
    assert "kinetic_type" in types
    assert len(types) >= 6


def test_pilot_blender_scene_declares_a_fallback() -> None:
    plan = _load_plan()
    blender_scenes = [s for s in plan.spec.scenes if s.type == "blender_3d"]
    assert len(blender_scenes) == 1
    scene = blender_scenes[0]
    assert scene.fallback_scene is not None
    assert scene.fallback_family == scene.fallback_scene.type


def test_pilot_every_scene_has_a_shot_plan() -> None:
    plan = _load_plan()
    assert all(scene.shot is not None for scene in plan.spec.scenes)
    intents = [scene.shot.intent for scene in plan.spec.scenes]
    assert all(len(intent) >= 3 for intent in intents)
