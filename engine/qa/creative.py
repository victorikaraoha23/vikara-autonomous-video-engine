"""Creative QA: sampled-frame vision review, strict scoring, and acceptance policy.

The reviewer receives multiple real frames per scene, including scene edges,
together with the scene plan and narration. The deterministic scorecard fails
closed: every category must be present and within range, all critical findings
block acceptance, and a vision review is mandatory for production acceptance.
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field, StrictInt, ValidationError, field_validator

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import MasterTimeline
from engine.director.providers import ProviderResponse, TextProvider, VisionProvider
from engine.director.storyboard import StoryboardValidationError, extract_json
from engine.observability.metrics import timed_llm
from engine.rendering.ffmpeg import _tool_paths

logger = logging.getLogger(__name__)

REVIEW_ATTEMPTS = 2
FRAMES_PER_SCENE = 3
DEFAULT_MAX_FRAMES = 24

CATEGORY_WEIGHTS: dict[str, float] = {
    "brand_consistency": 0.10,
    "composition": 0.10,
    "typography_readability": 0.10,
    "motion_quality": 0.10,
    "storytelling_relevance": 0.15,
    "scene_variety": 0.10,
    "character_consistency": 0.05,
    "environment_continuity": 0.05,
    "audio_delivery_integrity": 0.10,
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
    categories: dict[str, StrictInt] = Field(default_factory=dict)
    findings: list[CreativeFinding] = Field(default_factory=list, max_length=50)
    frames_reviewed: bool = False

    @field_validator("categories")
    @classmethod
    def validate_categories(cls, value: dict[str, int]) -> dict[str, int]:
        unknown = set(value) - set(CATEGORY_WEIGHTS)
        if unknown:
            raise ValueError(f"unknown creative QA categories: {sorted(unknown)}")
        for name, score in value.items():
            if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
                raise ValueError(f"category {name!r} must be an integer from 0 to 100")
        return value


@dataclass
class Scorecard:
    """Deterministic acceptance policy applied to a creative review."""

    overall: int
    categories: dict[str, int]
    blocking_findings: list[str] = field(default_factory=list)
    accepted: bool = False
    reasons: list[str] = field(default_factory=list)


def sample_frames(
    timeline: MasterTimeline,
    final_path: Path,
    output_dir: Path,
    max_frames: int = DEFAULT_MAX_FRAMES,
) -> list[Path]:
    """Sample scene entrances, middles, and exits for temporal visual review.

    Sampling scene edges makes cuts and transition continuity visible to the
    reviewer; the bounded cap prevents unbounded vision payload growth.
    """
    ffmpeg, _ = _tool_paths()
    frames_dir = Path(output_dir) / "qa" / "sampled_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    if max_frames <= 0:
        return []

    candidates: list[tuple[str, float]] = []
    for entry in timeline.entries:
        start = entry.start_frame
        end = start + entry.duration_frames - 1
        if end < start:
            continue
        positions = (
            ("__entrance", start + min(2, max(0, entry.duration_frames - 1))),
            ("", start + entry.duration_frames // 2),
            ("__exit", max(start, end - 2)),
        )
        for label, frame in positions:
            candidates.append((f"{entry.scene_id}{label}", frame / timeline.fps))

    # Preserve temporal order and avoid duplicate timestamps for very short scenes.
    unique: list[tuple[str, float]] = []
    seen: set[int] = set()
    for name, seconds in candidates:
        frame_number = round(seconds * timeline.fps)
        if frame_number not in seen:
            unique.append((name, seconds))
            seen.add(frame_number)
    if len(unique) > max_frames:
        if max_frames == 1:
            unique = [unique[len(unique) // 2]]
        else:
            indexes = {
                round(index * (len(unique) - 1) / (max_frames - 1))
                for index in range(max_frames)
            }
            unique = [item for index, item in enumerate(unique) if index in indexes]

    paths: list[Path] = []
    for name, at_second in unique:
        target = frames_dir / f"{name}.jpg"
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
        else:
            logger.warning(
                "Creative QA frame extraction failed",
                extra={"extra": {"frame": name, "stderr": result.stderr[-300:]}},
            )
    return paths


def scene_intent(scene: object) -> str:
    """Human-readable intent for any scene family."""
    for field_name in ("visual_goal", "headline", "phrase", "quote", "label", "title"):
        value = getattr(scene, field_name, None)
        if isinstance(value, str) and value.strip():
            return value
    return getattr(scene, "scene_id", "")


def _review_prompt(scenes: list[dict], frame_names: list[str], audio_context: dict) -> str:
    frame_note = (
        "You are reviewing REAL rendered frames sampled at scene entrances, "
        "midpoints, and exits, in chronological order: "
        + ", ".join(f"{index + 1}. {name}" for index, name in enumerate(frame_names))
        + "\nEvaluate visual continuity across adjacent samples, transitions, "
        "motion intent, readability, palette, clipping, overlap, and rendering defects.\n"
        if frame_names
        else "No rendered frames are available. This is a plan-only review and MUST NOT "
        "be considered evidence of visual quality.\n"
    )
    categories = ", ".join(f'"{name}": <integer 0-100>' for name in CATEGORY_WEIGHTS)
    return (
        "You are a strict creative QA reviewer for a produced short video.\n"
        f"{frame_note}"
        "Judge whether the production is coherent, each scene communicates its "
        "intent, narration matches the visuals, and the sequence maintains interest. "
        "Do not infer motion quality from a single still; use adjacent samples.\n"
        "character_consistency: the same character archetype must read as the same "
        "person across scenes (silhouette, proportions, color treatment); flag any "
        "scene where a recurring character changes identity or a declared archetype "
        "contradicts what the frames show. environment_continuity: recurring "
        "environments must keep their identity across scenes; meaningful scripted "
        "variation is fine, unexplained restyling is not. If the video contains no "
        "characters or no recurring environments, judge those categories from what "
        "the frames actually show and do not penalize their absence.\n"
        "Scene plan and narration:\n"
        f"{json.dumps(scenes, indent=2)}\n\n"
        "Audio delivery evidence (not an audio playback review):\n"
        f"{json.dumps(audio_context, indent=2)}\n\n"
        "Respond with ONE JSON object only:\n"
        '{"passed": <bool>, "summary": "<one paragraph>", '
        f'"categories": {{{categories}}}, '
        '"findings": [{"scene_id": "<scene_id or null>", '
        '"severity": "<critical|hard|major|minor|warning|advisory>", '
        '"category": "<one category or null>", '
        '"issue": "<specific actionable problem>"}]}\n'
        "Return every category exactly once. Scores must be integers from 0 to 100. "
        "critical/hard/major findings block acceptance; minor/warning/advisory do not. "
        "Score audio_delivery_integrity only from the supplied audio manifest and "
        "technical checks; do not claim to have listened or infer timbre/intelligibility. "
        "Caption quality may be judged from visible burned-in captions. An empty "
        "findings list means no issues were found, not that the video is automatically acceptable."
    )


def run_creative_review(
    provider: TextProvider,
    spec: VideoSpec,
    narration_segments: list[dict],
    frames: list[Path] | None = None,
    audio_context: dict | None = None,
) -> tuple[CreativeReview, ProviderResponse]:
    """Ask the provider for a structured creative verdict."""
    narration_by_scene = {
        s.get("scene_id"): s.get("text", "") for s in narration_segments if s.get("text")
    }
    scenes = []
    for scene in spec.scenes:
        shot = getattr(scene, "shot", None)
        character = getattr(scene, "character", None)
        environment = getattr(scene, "environment", None)
        scenes.append(
            {
                "scene_id": scene.scene_id,
                "type": scene.type,
                "duration_seconds": scene.duration_seconds,
                "intent": scene_intent(scene),
                "narration": narration_by_scene.get(scene.scene_id, ""),
                "shot_intent": getattr(shot, "intent", None),
                "camera_movement": getattr(shot, "camera_movement", None),
                "character_archetype": getattr(character, "archetype", None),
                "character_action": getattr(character, "action", None),
                "environment_kind": getattr(environment, "kind", None),
                "environment_motion": getattr(environment, "motion", None),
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
    audio_context = audio_context or {}
    audio_evidence = {
        "audio_present": bool(audio_context.get("audio_present")),
        "validated_narration_segments": sum(
            1 for item in audio_context.get("segments", [])
            if item.get("status") == "validated"
        ),
        "music_validated": bool(
            audio_context.get("music") and audio_context["music"].get("status") == "validated"
        ),
        "sound_effects_validated": sum(
            1 for item in audio_context.get("sound_effects", [])
            if item.get("status") == "validated"
        ),
        "captions_validated": bool(
            audio_context.get("captions") and audio_context["captions"].get("status") == "validated"
        ),
        "technical_audio_checks": [
            item for item in audio_context.get("technical_report", {}).get("checks", [])
            if item.get("name", "").startswith("audio_") or item.get("name", "") == "captions"
        ],
    }
    prompt = _review_prompt(scenes, frame_names, audio_evidence)
    system = "You are a video QA reviewer. Reply with exactly one JSON object."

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
                "Creative review output invalid; re-prompting",
                extra={"extra": {"error": str(exc)[:200]}},
            )
    raise CreativeQaError(
        f"Creative reviewer produced no parseable verdict after "
        f"{REVIEW_ATTEMPTS} attempts: {last_error}"
    )


def compute_scorecard(review: CreativeReview) -> Scorecard:
    """Apply a fail-closed acceptance policy; absent scores are zero, never defaults."""
    missing = sorted(set(CATEGORY_WEIGHTS) - set(review.categories))
    categories = {
        name: review.categories.get(name, 0)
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
    if missing:
        reasons.append(f"missing category scores: {', '.join(missing)}")
    if not review.passed:
        reasons.append("reviewer verdict is failed")
    if not review.frames_reviewed:
        reasons.append("rendered frames were not reviewed by a vision-capable provider")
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
