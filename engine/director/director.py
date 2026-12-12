"""The AI director: brief/script -> validated ProductionPlan.

All model output is parsed and Pydantic-validated. Malformed output triggers
one controlled repair re-prompt with the validation errors; failure after that
raises DirectorError, which is permanent (no retry) because retrying the same
prompt with the same model cannot fix a schema violation.
"""

from __future__ import annotations

import logging

from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator

from engine.animation.scene_spec import Scene, VideoSpec
from engine.director import formats, prompts
from engine.director.providers import ProviderResponse, TextProvider
from engine.observability.metrics import timed_llm
from engine.director.storyboard import (
    ProductionPlan,
    StoryboardValidationError,
    extract_json,
    validate_plan,
)
from engine.orchestration.retry import PermanentJobError

logger = logging.getLogger(__name__)

MAX_SCENE_REPAIRS_PER_ATTEMPT = 4


class DirectorError(PermanentJobError):
    """The director could not produce a valid plan; retrying will not help."""


class DirectorOptions(BaseModel):
    width: int = Field(default=1080, ge=64, le=4096)
    height: int = Field(default=1920, ge=64, le=4096)
    fps: int = 30
    target_seconds: float = Field(default=30.0, gt=0, le=600)
    tone: str = Field(default="", max_length=200)
    format: str = Field(default="standard")

    @field_validator("format")
    @classmethod
    def check_format(cls, value: str) -> str:
        formats.get_format(value)
        return value

    def to_context(self) -> prompts.PromptContext:
        return prompts.PromptContext(
            width=self.width,
            height=self.height,
            fps=self.fps,
            target_seconds=self.target_seconds,
            tone=self.tone,
            format=self.format,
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
        return self._generate(prompt, purpose="revision")

    def repair_scenes(
        self,
        spec: VideoSpec,
        targets: dict[str, list[str]],
    ) -> tuple[VideoSpec, list[str], list[str], ProviderResponse | None]:
        """Repair flagged scenes in place; every other scene stays identical.

        Each target scene is re-prompted individually and validated against the
        same strict Scene union used for full plans. A scene that cannot be
        repaired within the bounded attempts keeps its original payload and is
        reported in the returned failures list — it never silently changes.
        Returns (new_spec, changed_scene_ids, failures, last_provider_response).
        """
        ordered_ids = [
            scene.scene_id for scene in spec.scenes if scene.scene_id in targets
        ][:MAX_SCENE_REPAIRS_PER_ATTEMPT]
        if not ordered_ids:
            raise ValueError("repair_scenes called with no resolvable target scenes")
        scenes = list(spec.scenes)
        changed: list[str] = []
        failures: list[str] = []
        last_response: ProviderResponse | None = None
        scene_adapter = TypeAdapter(Scene)
        for scene_id in ordered_ids:
            index = next(i for i, s in enumerate(scenes) if s.scene_id == scene_id)
            original = scenes[index]
            prompt = prompts.revision_scene_prompt(
                original.model_dump(),
                targets[scene_id],
                scene_id,
                spec.width,
                spec.height,
                spec.fps,
            )
            response = timed_llm(
                self.provider,
                lambda: self.provider.complete(prompts.SYSTEM_PROMPT, prompt),
                "scene_repair",
            )
            last_response = response
            repaired = None
            last_error: Exception | None = None
            for remaining in range(self.repair_attempts + 1):
                try:
                    raw = extract_json(response.text)
                    if not isinstance(raw, dict):
                        raise StoryboardValidationError(
                            ["scene repair must return a single JSON object"]
                        )
                    raw["scene_id"] = scene_id
                    repaired = scene_adapter.validate_python(raw)
                    break
                except (StoryboardValidationError, ValidationError, ValueError) as exc:
                    last_error = exc
                    if remaining < self.repair_attempts:
                        errors_text = (
                            last_error.errors_text
                            if isinstance(last_error, StoryboardValidationError)
                            else [str(last_error)[:400]]
                        )
                        response = timed_llm(
                            self.provider,
                            lambda: self.provider.complete(
                                prompts.SYSTEM_PROMPT,
                                prompt + prompts.repair_suffix(errors_text),
                            ),
                            "scene_repair",
                        )
                        last_response = response
            if repaired is None:
                failures.append(f"{scene_id}: {last_error}")
                logger.warning(
                    "Scene repair failed; keeping original scene",
                    extra={"extra": {"scene_id": scene_id, "error": str(last_error)[:200]}},
                )
                continue
            scenes[index] = repaired
            changed.append(scene_id)
        if not changed:
            return spec, changed, failures, last_response
        payload = spec.model_dump()
        payload["scenes"] = [scene.model_dump() for scene in scenes]
        try:
            new_spec = VideoSpec.model_validate(payload)
        except ValidationError as exc:
            raise DirectorError(f"Repaired spec is invalid: {exc}") from exc
        return new_spec, changed, failures, last_response

    def _generate(self, prompt: str, purpose: str = "storyboard") -> tuple[ProductionPlan, ProviderResponse]:
        response = timed_llm(
            self.provider,
            lambda: self.provider.complete(prompts.SYSTEM_PROMPT, prompt),
            purpose,
        )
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
            response = timed_llm(
                self.provider,
                lambda: self.provider.complete(prompts.SYSTEM_PROMPT, repair_prompt),
                purpose,
            )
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
