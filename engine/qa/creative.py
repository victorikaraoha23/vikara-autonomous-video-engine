"""Creative QA: vision review of sampled frames, scoring, and acceptance policy.

The reviewer receives the actual rendered frames (when the configured provider
supports vision) together with the scene plan and narration, returns category
scores and tiered findings, and a deterministic Python scorecard applies the
acceptance policy: no blocking findings, overall >= 85, every category >= 80.
Frame sampling and the contact sheet are deterministic ffmpeg work, so the
artifacts exist for human review regardless of the AI verdict.
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import MasterTimeline
from engine.director.providers import ProviderResponse, TextProvider, VisionProvider
from engine.director.storyboard import StoryboardValidationError, extract_json
from engine.observability.metrics import timed_llm
from engine.rendering.ffmpeg import _tool_paths

logger = logging.getLogger(__name__)

REVIEW_ATTEMPTS = 2

CATEGORY_WEIGHTS: dict[str, float] = {
    "brand_consistency": 0.15,
    "composition": 0.15,
    "typography_readability": 0.10,
    "motion_quality": 0.10,
    "storytelling_relevance": 0.15,
    "scene_variety": 0.10,
    "audio_quality": 0.10,
    "caption_quality": 0.05,
    "technical_integrity": 0.10,
}

BLOCKING_SEVERITIES = frozenset({"critical", "hard", "major"})
MIN_OVERALL_SCORE = 85
MIN_CATEGORY_SCORE = 80


class CreativeQaError(Exception):
    """The creative reviewer could not produce a parseable verdict."""


class CreativeFinding(BaseModel):
    scene_id: str | None = None
    severity: str = Field(pattern=r"^(critical|hard|major|minor|warning|advisory)$")
    category: str | None = None
    issue: str = Field(min_length=3, max_length=1000)


class CreativeReview(BaseModel):
    passed: bool
    summary: str = Field(default="", max_length=2000)
    categories: dict[str, int] = Field(default_factory=dict)
    findings: list[CreativeFinding] = Field(default_factory=list, max_length=50)
    frames_reviewed: bool = False


@dataclass
class Scorecard:
    """Deterministic acceptance policy applied to a creative review."""

    overall: int
    categories: dict[str, int]
    blocking_findings: list[str] = field(default_factory=list)
    accepted: bool = False
    reasons: list[str] = field(default_factory=list)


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


def scene_intent(scene: object) -> str:
    """Human-readable intent for any scene family."""
    for field_name in ("visual_goal", "headline", "phrase", "quote", "label", "title"):
        value = getattr(scene, field_name, None)
        if isinstance(value, str) and value.strip():
            return value
    return getattr(scene, "scene_id", "")


def _review_prompt(scenes: list[dict], frame_names: list[str]) -> str:
    frame_note = (
        "You are reviewing REAL rendered frames from the video, in scene order: "
        + ", ".join(f"{index + 1}. {name}" for index, name in enumerate(frame_names))
        + "\nJudge the actual visual output: composition, readability, brand palette, "
        "clipping, overlap, rendering defects.\n"
        if frame_names
        else "No frames are available in this environment; judge the production plan "
        "only and note that visual review was not possible.\n"
    )
    return (
        "You are a strict creative QA reviewer for a produced short video.\n"
        f"{frame_note}"
        "Judge whether the production is coherent, each scene communicates its "
        "intent, narration matches the visuals, and the sequence maintains interest.\n"
        "Scene plan and narration:\n"
        f"{json.dumps(scenes, indent=2)}\n\n"
        "Respond with ONE JSON object only:\n"
        '{"passed": <bool>, "summary": "<one paragraph>", '
        '"categories": {"brand_consistency": <0-100>, "composition": <0-100>, '
        '"typography_readability": <0-100>, "motion_quality": <0-100>, '
        '"storytelling_relevance": <0-100>, "scene_variety": <0-100>, '
        '"audio_quality": <0-100>, "caption_quality": <0-100>, '
        '"technical_integrity": <0-100>}, '
        '"findings": [{"scene_id": "<scene_id or null>", '
        '"severity": "<critical|hard|major|minor|warning|advisory>", '
        '"category": "<one category or null>", '
        '"issue": "<specific actionable problem>"}]}\n'
        "critical/hard/major findings block acceptance; minor/warning/advisory do not. "
        "An empty findings list means passed. Use the exact category keys above."
    )


def run_creative_review(
    provider: TextProvider,
    spec: VideoSpec,
    narration_segments: list[dict],
    frames: list[Path] | None = None,
) -> tuple[CreativeReview, ProviderResponse]:
    """Ask the provider for one structured creative verdict, reviewing frames if possible."""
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
    image_payloads: list[tuple[str, bytes]] = []
    frame_names: list[str] = []
    if frames and isinstance(provider, VisionProvider):
        for frame in frames:
            try:
                image_payloads.append((frame.name, frame.read_bytes()))
                frame_names.append(frame.stem)
            except OSError:
                logger.warning(
                    "Sampled frame unreadable", extra={"extra": {"frame": str(frame)}}
                )
    prompt = _review_prompt(scenes, frame_names)
    system = "You are a video QA reviewer. You reply with exactly one JSON object."

    def attempt() -> ProviderResponse:
        if isinstance(provider, VisionProvider) and image_payloads:
            return timed_llm(
                provider,
                lambda: provider.complete_with_images(system, prompt, image_payloads),
                "creative_review",
            )
        return timed_llm(
            provider,
            lambda: provider.complete(system, prompt),
            "creative_review",
        )

    last_error: Exception | None = None
    for _ in range(REVIEW_ATTEMPTS):
        response = attempt()
        try:
            raw = extract_json(response.text)
            review = CreativeReview.model_validate(raw)
            review.frames_reviewed = bool(image_payloads)
            if not review.passed and not review.findings:
                last_error = StoryboardValidationError(
                    ["'passed' is false but findings is empty; list concrete findings"]
                )
                logger.warning("Creative verdict inconsistent; re-prompting")
                continue
            return review, response
        except (StoryboardValidationError, ValidationError) as exc:
            last_error = exc
            logger.warning(
                "Creative review output unparseable; re-prompting",
                extra={"extra": {"error": str(exc)[:200]}},
            )
    raise CreativeQaError(
        f"Creative reviewer produced no parseable verdict after "
        f"{REVIEW_ATTEMPTS} attempts: {last_error}"
    )


def compute_scorecard(review: CreativeReview) -> Scorecard:
    """Apply the deterministic acceptance policy to a creative review."""
    categories = {
        name: int(review.categories.get(name, MIN_CATEGORY_SCORE))
        for name in CATEGORY_WEIGHTS
    }
    overall = round(
        sum(categories[name] * weight for name, weight in CATEGORY_WEIGHTS.items())
    )
    blocking = [
        f"[{finding.severity}] {finding.scene_id or 'general'}: {finding.issue}"
        for finding in review.findings
        if finding.severity in BLOCKING_SEVERITIES
    ]
    reasons: list[str] = []
    if blocking:
        reasons.append(f"{len(blocking)} blocking finding(s)")
    if overall < MIN_OVERALL_SCORE:
        reasons.append(f"overall score {overall} below {MIN_OVERALL_SCORE}")
    weak = [name for name, score in categories.items() if score < MIN_CATEGORY_SCORE]
    if weak:
        reasons.append(f"categories below {MIN_CATEGORY_SCORE}: {', '.join(sorted(weak))}")
    accepted = not reasons and review.passed
    return Scorecard(
        overall=overall,
        categories=categories,
        blocking_findings=blocking,
        accepted=accepted,
        reasons=reasons,
    )
