"""Director format presets: vocabulary, defaults, and prompt guidance."""

from __future__ import annotations

import pytest

from engine.director.director import DirectorOptions
from engine.director.formats import (
    FORMAT_NAMES,
    format_guidance_block,
    get_format,
)
from engine.director.prompts import PromptContext, brief_plan_prompt


def test_standard_format_has_no_guidance_block() -> None:
    assert format_guidance_block("standard", 30.0) == ""


def test_short_explainer_format_shape() -> None:
    fmt = get_format("short_explainer")
    assert fmt.min_scene_seconds == 2.0
    assert fmt.max_scene_seconds == 4.0
    assert "20-60 second" in fmt.guidance
    block = format_guidance_block("short_explainer", 45.0)
    assert "Format preset: short_explainer" in block
    assert "45 seconds" in block


def test_unknown_format_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown director format"):
        get_format("cinematic_universe")
    with pytest.raises(Exception):
        DirectorOptions(format="cinematic_universe")


def test_format_names_include_defaults() -> None:
    assert "standard" in FORMAT_NAMES
    assert "short_explainer" in FORMAT_NAMES
    assert "history_documentary" in FORMAT_NAMES


def test_history_documentary_format_shape() -> None:
    fmt = get_format("history_documentary")
    assert fmt.min_scene_seconds == 5.0
    assert fmt.max_scene_seconds == 8.0
    assert "TikTok 9:16" in fmt.guidance
    assert "documentary_vignette" in fmt.guidance
    block = format_guidance_block("history_documentary", 90.0)
    assert "Format preset: history_documentary" in block
    assert "90 seconds" in block


def test_short_explainer_prompt_includes_gag_arc() -> None:
    context = PromptContext(
        width=1080,
        height=1920,
        target_seconds=45.0,
        format="short_explainer",
    )
    prompt = brief_plan_prompt("Meetings vs email", context)
    assert "Format preset: short_explainer" in prompt
    assert "punchline" in prompt
    assert "question to the viewer" in prompt


def test_standard_prompt_has_no_format_block() -> None:
    prompt = brief_plan_prompt("Anything", PromptContext())
    assert "Format preset" not in prompt
