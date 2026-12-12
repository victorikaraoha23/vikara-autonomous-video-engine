"""The short-explainer pilot must satisfy every structural storytelling gate."""

from __future__ import annotations

import json
from pathlib import Path

from engine.director.formats import get_format
from engine.director.storyboard import validate_plan
from engine.director.storyboard_check import (
    storyboard_errors,
    storyboard_warnings,
)

PILOT_PLAN = (
    Path(__file__).resolve().parents[2] / "examples" / "pilot_meeting_email.plan.json"
)


def _load_plan():
    return validate_plan(json.loads(PILOT_PLAN.read_text(encoding="utf-8")))


def test_short_pilot_passes_storyboard_gates() -> None:
    plan = _load_plan()
    assert storyboard_errors(plan) == []
    assert storyboard_warnings(plan, target_seconds=40) == []


def test_short_pilot_is_actually_short() -> None:
    plan = _load_plan()
    total = sum(scene.duration_seconds for scene in plan.spec.scenes)
    assert 20.0 <= total <= 60.0


def test_short_pilot_scenes_respect_format_bounds() -> None:
    plan = _load_plan()
    fmt = get_format("short_explainer")
    for scene in plan.spec.scenes:
        assert fmt.min_scene_seconds <= scene.duration_seconds <= fmt.max_scene_seconds


def test_short_pilot_uses_the_gag_arc() -> None:
    plan = _load_plan()
    roles = [beat.role for beat in plan.beats]
    assert roles[0] == "hook"
    assert roles[-1] == "cta"
    assert "escalation" in roles
    assert "revelation" in roles


def test_short_pilot_is_stickman_style() -> None:
    plan = _load_plan()
    character_scenes = [
        scene
        for scene in plan.spec.scenes
        if scene.type == "character_scene"
    ]
    assert character_scenes, "the short explainer needs character gags"
    for scene in character_scenes:
        members = list(scene.characters or [scene.character])
        for member in members:
            assert member.style == "stickman"


def test_short_pilot_uses_staging_and_bubbles() -> None:
    plan = _load_plan()
    ensembles = [
        scene
        for scene in plan.spec.scenes
        if scene.type == "character_scene" and scene.characters
    ]
    bubbles = [
        scene for scene in plan.spec.scenes if getattr(scene, "speech_bubble", None)
    ]
    assert ensembles, "staged pairs are the core of the format"
    assert bubbles, "speech-bubble punchlines are the core of the format"


def test_short_pilot_declares_comedic_accents() -> None:
    plan = _load_plan()
    events = [
        event.event
        for scene in plan.spec.scenes
        for event in (scene.audio_events or [])
    ]
    assert {"boing", "pop", "ding"} & set(events)
