"""Creative QA: AI review of sampled frames, narration, and scene intent.

The reviewer is the same provider configured for the director; it receives a
structured prompt (scene list, narration segments, sampled frame paths) and
must return one JSON verdict. Frame sampling itself is deterministic ffmpeg
work, so the artifacts exist for human review regardless of the AI verdict.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import MasterTimeline
from engine.director.providers import ProviderResponse, TextProvider
from engine.director.storyboard import StoryboardValidationError, extract_json
from engine.rendering.ffmpeg import _tool_paths

logger = logging.getLogger(__name__)

REVIEW_ATTEMPTS = 2

_INTENT_FIELDS = ("visual_goal", "headline", "phrase", "quote", "label", "title")


def scene_intent(scene: object) -> str:
    """Human-readable intent for any scene family."""
    for field in _INTENT_FIELDS:
        value = getattr(scene, field, None)
        if isinstance(value, str) and value.strip():
            return value
    return getattr(scene, "scene_id", "")


class CreativeQaError(Exception):
    """The creative reviewer could not produce a parseable verdict."""


class CreativeFinding(BaseModel):
    scene_id: str | None = None
    severity: str = Field(pattern=r"^(minor|major)$")
    issue: str = Field(min_length=3, max_length=1000)


class CreativeReview(BaseModel):
    passed: bool
    summary: str = Field(default="", max_length=2000)
    findings: list[CreativeFinding] = Field(default_factory=list, max_length=50)


def sample_frames(
    timeline: MasterTimeline, final_path: Path, output_dir: Path, max_frames: int = 12
) -> list[Path]:
    """Extract one mid-scene frame per scene (bounded), for review and humans."""
    ffmpeg, _ = _tool_paths()
    frames_dir = Path(output_dir) / "qa" / "sampled_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for entry in timeline.entries[:max_frames]:
        at_second = (entry.start_frame + entry.duration_frames / 2) / timeline.fps
        target = frames_dir / f"{entry.scene_id}.jpg"
        result = subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-ss", f"{max(0.0, at_second):.3f}", "-i", str(final_path),
                "-frames:v", "1", "-q:v", "3", str(target),
            ],
            capture_output=True, text=True, timeout=300,
        )
        if result.returncode == 0 and target.exists():
            paths.append(target)
    return paths


def run_creative_review(
    provider: TextProvider,
    spec: VideoSpec,
    narration_segments: list[dict],
) -> tuple[CreativeReview, ProviderResponse]:
    """Ask the provider for one structured creative verdict."""
    narration_by_scene = {
        s.get("scene_id"): s.get("text", "") for s in narration_segments if s.get("text")
    }
    scenes = []
    for scene in spec.scenes:
        scenes.append(
            {
                "scene_id": scene.scene_id,
                "type": scene.type,
                "duration_seconds": scene.duration_seconds,
                "intent": scene_intent(scene),
                "narration": narration_by_scene.get(scene.scene_id, ""),
            }
        )
    prompt = (
        "You are a strict creative QA reviewer for a produced short video.\n"
        "Judge whether the production plan is coherent, each scene communicates its "
        "intent, narration matches the visuals, and the sequence maintains interest.\n"
        "Scene plan and narration:\n"
        f"{json.dumps(scenes, indent=2)}\n\n"
        "Respond with ONE JSON object only:\n"
        '{"passed": <bool>, "summary": "<one paragraph>", "findings": '
        '[{"scene_id": "<scene_id or null>", "severity": "<minor|major>", '
        '"issue": "<specific actionable problem>"}]}\n'
        "Only include findings for concrete problems; an empty findings list means passed."
    )
    last_error: Exception | None = None
    for attempt in range(1, REVIEW_ATTEMPTS + 1):
        response = provider.complete(
            "You are a video QA reviewer. You reply with exactly one JSON object.",
            prompt,
        )
        try:
            raw = extract_json(response.text)
            review = CreativeReview.model_validate(raw)
            if not review.passed and not review.findings:
                last_error = StoryboardValidationError(
                    ["'passed' is false but findings is empty; list concrete findings"]
                )
                logger.warning(
                    "Creative verdict inconsistent; re-prompting",
                    extra={"extra": {"attempt": attempt}},
                )
                continue
            return review, response
        except (StoryboardValidationError, ValidationError) as exc:
            last_error = exc
            logger.warning(
                "Creative review output unparseable; re-prompting",
                extra={"extra": {"attempt": attempt, "error": str(exc)[:200]}},
            )
    raise CreativeQaError(
        f"Creative reviewer produced no parseable verdict after "
        f"{REVIEW_ATTEMPTS} attempts: {last_error}"
    )
