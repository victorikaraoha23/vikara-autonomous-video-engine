"""The AI director: brief/script -> validated ProductionPlan.

All model output is parsed and Pydantic-validated. Malformed output triggers
one controlled repair re-prompt with the validation errors; failure after that
raises DirectorError, which is permanent (no retry) because retrying the same
prompt with the same model cannot fix a schema violation.
"""

from __future__ import annotations

import logging

from pydantic import BaseModel, Field

from engine.animation.scene_spec import VideoSpec
from engine.director import prompts
from engine.director.providers import ProviderResponse, TextProvider
from engine.director.storyboard import (
    ProductionPlan,
    StoryboardValidationError,
    extract_json,
    validate_plan,
)
from engine.orchestration.retry import PermanentJobError

logger = logging.getLogger(__name__)


class DirectorError(PermanentJobError):
    """The director could not produce a valid plan; retrying will not help."""


class DirectorOptions(BaseModel):
    width: int = Field(default=1080, ge=64, le=4096)
    height: int = Field(default=1920, ge=64, le=4096)
    fps: int = 30
    target_seconds: float = Field(default=30.0, gt=0, le=600)
    tone: str = Field(default="", max_length=200)

    def to_context(self) -> prompts.PromptContext:
        return prompts.PromptContext(
            width=self.width,
            height=self.height,
            fps=self.fps,
            target_seconds=self.target_seconds,
            tone=self.tone,
        )


class Director:
    def __init__(self, provider: TextProvider, repair_attempts: int = 1) -> None:
        self.provider = provider
        self.repair_attempts = max(0, repair_attempts)

    def plan_from_brief(self, brief: str, options: DirectorOptions | None = None) -> tuple[ProductionPlan, ProviderResponse]:
        options = options or DirectorOptions()
        prompt = prompts.brief_plan_prompt(brief, options.to_context())
        return self._generate(prompt)

    def plan_from_script(self, script: str, options: DirectorOptions | None = None) -> tuple[ProductionPlan, ProviderResponse]:
        options = options or DirectorOptions()
        prompt = prompts.script_plan_prompt(script, options.to_context())
        return self._generate(prompt)

    def plan_revision(
        self,
        previous_spec: VideoSpec | dict,
        findings: list[str],
    ) -> tuple[ProductionPlan, ProviderResponse]:
        previous = (
            previous_spec.model_dump()
            if isinstance(previous_spec, VideoSpec)
            else previous_spec
        )
        prompt = prompts.revision_plan_prompt(previous, findings)
        return self._generate(prompt)

    def _generate(self, prompt: str) -> tuple[ProductionPlan, ProviderResponse]:
        response = self.provider.complete(prompts.SYSTEM_PROMPT, prompt)
        last_error: StoryboardValidationError | None = None
        try:
            raw = extract_json(response.text)
            plan = validate_plan(raw)
            return plan, response
        except StoryboardValidationError as exc:
            last_error = exc
            logger.warning(
                "Storyboard validation failed; requesting repair",
                extra={"extra": {"errors": exc.errors[:5]}},
            )
        for _ in range(self.repair_attempts):
            repair_prompt = prompt + prompts.repair_suffix(last_error.errors_text)
            response = self.provider.complete(prompts.SYSTEM_PROMPT, repair_prompt)
            try:
                raw = extract_json(response.text)
                plan = validate_plan(raw)
                return plan, response
            except StoryboardValidationError as exc:
                last_error = exc
        raise DirectorError(
            f"Model produced an invalid storyboard after "
            f"{1 + self.repair_attempts} attempt(s): {last_error}"
        )
