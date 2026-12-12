"""Shot-plan execution contract: director language maps to executable actions."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from engine.animation.families import ShotPlan
from engine.animation.shot_execution import (
    resolve_shot_execution,
    shot_execution_errors,
)


def _plan(**overrides) -> ShotPlan:
    fields = {"intent": "a character hesitates before a branching corridor"}
    fields.update(overrides)
    return ShotPlan(**fields)


def test_empty_directions_resolve_to_defaults():
    execution = resolve_shot_execution(_plan())
    assert execution.subject_action == "idle"
    assert execution.environment_action == "static"
    assert execution.background_action == "none"
    assert execution.unsupported == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("she walks through the corridor", "walking"),
        ("crosses the room slowly", "walking"),
        ("hesitates at the threshold", "hesitating"),
        ("pauses, frozen mid-step", "hesitating"),
        ("reaches toward the door handle", "reaching"),
        ("touches the mirror", "reaching"),
        ("turns to look back", "turning"),
        ("glances around the room", "turning"),
        ("sprints across the hallway", "running"),
        ("rushes toward the exit", "running"),
        ("points at the rising chart", "pointing"),
        ("presents the idea to the room", "presenting"),
        ("ponders the choice in silence", "thinking"),
        ("cheers as the number lands", "celebrating"),
        ("throws his arms up in victory", "celebrating"),
        ("stands alone", "idle"),
        ("waits without moving", "idle"),
    ],
)
def test_subject_action_keyword_resolution(text: str, expected: str):
    assert resolve_shot_execution(_plan(subject_action=text)).subject_action == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("the corridor recedes behind her", "receding"),
        ("doorways multiply outward", "expanding"),
        ("the room expands and widens", "expanding"),
        ("the hallway loops back on itself", "looping"),
        ("walls circle endlessly", "looping"),
        ("the space holds still", "static"),
    ],
)
def test_environment_action_keyword_resolution(text: str, expected: str):
    execution = resolve_shot_execution(_plan(environment_action=text))
    assert execution.environment_action == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("dust drifts through the light", "drifting"),
        ("particles float suspended", "drifting"),
        ("the light pulses like a heartbeat", "pulsing"),
        ("shadows converge on the figure", "converging"),
        ("walls close in slowly", "converging"),
        ("", "none"),
    ],
)
def test_background_action_keyword_resolution(text: str, expected: str):
    execution = resolve_shot_execution(_plan(background_action=text))
    assert execution.background_action == expected


def test_unsupported_requests_are_reported_never_silently_ignored():
    execution = resolve_shot_execution(
        _plan(
            subject_action="cartwheels across the ceiling",
            environment_action="the room does a somersault",
        )
    )
    assert execution.subject_action == "idle"
    assert execution.environment_action == "static"
    assert len(execution.unsupported) == 2
    assert any("subject_action" in issue for issue in execution.unsupported)
    assert any("environment_action" in issue for issue in execution.unsupported)


def test_constrained_vocabularies_pass_through():
    execution = resolve_shot_execution(
        _plan(
            shot_type="close_up",
            camera_movement="push_in",
            lighting_direction="back_light",
            color_treatment="signature_accent",
        )
    )
    assert execution.shot_type == "close_up"
    assert execution.camera_movement == "push_in"
    assert execution.lighting_direction == "back_light"
    assert execution.color_treatment == "signature_accent"


def test_shot_plan_rejects_out_of_vocabulary_values():
    with pytest.raises(ValidationError):
        _plan(shot_type="drone_shot")


class _FakeScene:
    def __init__(self, scene_id: str, shot: ShotPlan | None):
        self.scene_id = scene_id
        self.shot = shot


class _FakePlan:
    def __init__(self, scenes):
        self.spec = type("Spec", (), {"scenes": scenes})()


def test_shot_execution_errors_attribute_scenes():
    plan = _FakePlan(
        [
            _FakeScene("scene_ok", _plan(subject_action="walks forward")),
            _FakeScene(
                "scene_bad",
                _plan(subject_action="cartwheels across the ceiling"),
            ),
            _FakeScene("scene_unshot", None),
        ]
    )
    errors = shot_execution_errors(plan)
    assert len(errors) == 1
    assert errors[0].startswith("scene_bad:")
