from __future__ import annotations

import pytest

from engine.orchestration.state_machine import (
    can_transition,
    is_terminal,
    validate_transition,
)


def test_queued_moves_to_rendering():
    assert can_transition("queued", "rendering")


def test_rendering_moves_to_completed_or_failed():
    assert can_transition("rendering", "completed")
    assert can_transition("rendering", "failed")


def test_failed_can_be_requeued():
    assert can_transition("failed", "queued")


def test_completed_is_terminal():
    assert is_terminal("completed")
    assert not can_transition("completed", "rendering")


def test_invalid_transition_raises():
    with pytest.raises(ValueError):
        validate_transition("completed", "rendering")


def test_same_state_is_noop():
    validate_transition("queued", "queued")
