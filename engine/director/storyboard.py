"""Storyboard validation: the only path from model output to a production plan.

Every AI output passes through strict Pydantic validation before anything is
rendered; malformed output is either repaired via a re-prompt (see Director)
or fails the job cleanly.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator

from engine.animation.families import REMOTION_FAMILY_TYPES
from engine.animation.scene_spec import VideoSpec
from engine.director.formats import SINGLE_FAMILY_FORMATS
from engine.director.storyboard_check import storyboard_errors
from engine.director.understanding import ContentUnderstanding, NarrativeBeat, NarrativeStructure


class StoryboardValidationError(Exception):
    """Model output could not be parsed or does not satisfy the plan schema."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors[:5]))

    @property
    def errors_text(self) -> str:
        return "\n".join(f"- {error}" for error in self.errors)


class ProductionPlan(BaseModel):
    """Validated creative plan: brief + narration + the renderable VideoSpec.

    content_understanding, narrative, and beats are the director's creative
    reasoning; they are optional so plans produced before the director upgrade
    (and spec-direct submissions) keep validating unchanged.
    """

    title: str = Field(min_length=1, max_length=200)
    brief: str = Field(min_length=1, max_length=2000)
    audience: str = Field(default="", max_length=500)
    narration_script: str = Field(min_length=1, max_length=12000)
    spec: VideoSpec
    content_understanding: ContentUnderstanding | None = None
    narrative: NarrativeStructure | None = None
    beats: list[NarrativeBeat] = Field(default_factory=list, max_length=12)
    format: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def check_narration_binding(self) -> ProductionPlan:
        bindings = [scene.narration for scene in self.spec.scenes]
        if not any(binding is not None for binding in bindings):
            return self
        missing = [
            scene.scene_id
            for scene, binding in zip(self.spec.scenes, bindings)
            if binding is None
        ]
        if missing:
            raise ValueError(
                "narration must be bound to every scene or none; "
                f"unbound scenes: {missing[:5]}"
            )

        def norm(value: str) -> str:
            return " ".join(value.lower().split())

        bound = norm(" ".join(binding.strip() for binding in bindings))
        script = norm(self.narration_script)
        if bound != script:
            raise ValueError(
                "scene narration bindings must reconstruct narration_script "
                "exactly: same sentences, same order, no omissions or overlaps"
            )
        return self

    @model_validator(mode="after")
    def check_storyboard_composition(self) -> ProductionPlan:
        if self.format in SINGLE_FAMILY_FORMATS:
            return self
        streak = 0
        previous: str | None = None
        for scene in self.spec.scenes:
            if scene.type in REMOTION_FAMILY_TYPES:
                streak = streak + 1 if scene.type == previous else 1
                if streak > 2:
                    raise ValueError(
                        "three consecutive scenes use the same composition "
                        f"({scene.type}); vary the scene families"
                    )
                previous = scene.type
            else:
                streak = 0
                previous = None
        return self


def extract_json(text: str) -> dict[str, Any]:
    """Extract the first JSON object from model text, tolerating fences and prose."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        first_newline = cleaned.find("\n")
        if first_newline != -1:
            cleaned = cleaned[first_newline + 1 :]
        if cleaned.rstrip().endswith("```"):
            cleaned = cleaned.rstrip()[:-3]
        cleaned = cleaned.strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise StoryboardValidationError(["No JSON object found in the model output"])
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise StoryboardValidationError([f"Model output is not valid JSON: {exc}"]) from exc
    if not isinstance(parsed, dict):
        raise StoryboardValidationError(["Model output JSON is not an object"])
    return parsed


def validate_plan(raw: dict[str, Any]) -> ProductionPlan:
    """Validate raw model JSON into a ProductionPlan, collecting readable errors.

    Beyond schema validation, structural storyboard rules (beat coverage,
    shot diversity, narration fit) are enforced here so the director's
    bounded repair loop can correct them before any asset is generated.
    """
    try:
        plan = ProductionPlan.model_validate(raw)
    except ValidationError as exc:
        errors = [
            f"{'.'.join(str(part) for part in error['loc']) or 'root'}: {error['msg']}"
            for error in exc.errors()
        ]
        raise StoryboardValidationError(errors) from exc
    structural = storyboard_errors(plan)
    if structural:
        raise StoryboardValidationError(structural)
    return plan
