"""Storyboard-level validation and the inspectable storyboard document.

Schema validation proves a plan is well-formed; these checks prove it is a
coherent story: every scene carried by a narrative beat, narration bound to
scenes without gaps or overlaps, shot plans present, and no narration that
cannot physically fit its scene. Structural errors are raised during plan
validation so the director's bounded repair loop can fix them before any
expensive asset is generated; warnings are recorded in the storyboard
document for human inspection.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from engine.animation.shot_execution import (
    resolve_shot_execution,
    shot_execution_errors,
)
from engine.director.understanding import LEGACY_BEAT_ROLES

if TYPE_CHECKING:
    from engine.director.storyboard import ProductionPlan

SPEAKING_WORDS_PER_SECOND = 2.6
NARRATION_TEMPO_CEILING = 1.35
NARRATION_TAIL_MARGIN_SECONDS = 0.2
MAX_CONSECUTIVE_SAME_SHOT_TYPE = 4
DURATION_DRIFT_TOLERANCE = 0.25

RENDERING_BACKENDS = {"remotion_typography": "remotion", "blender_3d": "blender"}


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _estimated_narration_seconds(text: str) -> float:
    return len(text.split()) / SPEAKING_WORDS_PER_SECOND


def _beat_coverage_issues(plan: ProductionPlan) -> list[str]:
    """Beat-coverage problems: duplicates, unknown ids, uncovered scenes."""
    issues: list[str] = []
    scene_ids = [scene.scene_id for scene in plan.spec.scenes]
    covered: list[str] = []
    for beat in plan.beats:
        covered.extend(beat.scene_ids)
    duplicates = sorted({sid for sid in covered if covered.count(sid) > 1})
    if duplicates:
        issues.append(f"beats cover scene ids more than once: {duplicates[:5]}")
    unknown = sorted(set(covered) - set(scene_ids))
    if unknown:
        issues.append(f"beats reference unknown scene ids: {unknown[:5]}")
    missing = sorted(set(scene_ids) - set(covered))
    if missing:
        issues.append(f"scenes not carried by any narrative beat: {missing[:5]}")
    return issues


def is_legacy_plan(plan: ProductionPlan) -> bool:
    """Legacy plans predate the director upgrade: no beats, or legacy roles.

    Legacy plans keep validating under the older, looser rules; every plan
    produced by the current director is held to the full contract.
    """
    if not plan.beats:
        return True
    return any(beat.role in LEGACY_BEAT_ROLES for beat in plan.beats)


def storyboard_errors(plan: ProductionPlan) -> list[str]:
    """Structural storyboard violations; empty means the plan may proceed.

    Plans that still use the legacy beat vocabulary (development /
    key_insight) keep validating: their incomplete beat coverage is
    downgraded to a warning instead of an error. Legacy compatibility never
    bypasses validation for new production plans: those require complete
    beat coverage, a shot plan for every scene, and shot requests the
    renderer can actually execute.
    """
    errors: list[str] = []
    legacy = is_legacy_plan(plan)

    if plan.beats:
        for issue in _beat_coverage_issues(plan):
            if legacy and issue.startswith("scenes not carried"):
                continue
            errors.append(issue)

    if not legacy:
        unshot = [scene.scene_id for scene in plan.spec.scenes if scene.shot is None]
        if unshot:
            errors.append(
                "every scene in a production plan needs a shot plan: "
                f"{unshot[:5]}"
            )
        errors.extend(shot_execution_errors(plan))

    streak = 0
    previous: str | None = None
    for scene in plan.spec.scenes:
        shot_type = scene.shot.shot_type if scene.shot is not None else None
        if shot_type is None:
            streak = 0
            previous = None
            continue
        streak = streak + 1 if shot_type == previous else 1
        if streak > MAX_CONSECUTIVE_SAME_SHOT_TYPE:
            errors.append(
                f"{MAX_CONSECUTIVE_SAME_SHOT_TYPE + 1} consecutive scenes use "
                f"shot_type {shot_type!r}; vary the shot types"
            )
            streak = 0
        previous = shot_type

    for scene in plan.spec.scenes:
        if scene.narration is None:
            continue
        budget = (scene.duration_seconds - NARRATION_TAIL_MARGIN_SECONDS) * (
            NARRATION_TEMPO_CEILING
        )
        estimate = _estimated_narration_seconds(scene.narration)
        if estimate > budget:
            errors.append(
                f"{scene.scene_id}: bound narration needs about {estimate:.1f}s "
                f"but the scene lasts only {scene.duration_seconds:.1f}s; "
                "lengthen the scene or shorten the narration"
            )
    return errors


def storyboard_warnings(
    plan: ProductionPlan, *, target_seconds: float | None = None
) -> list[str]:
    """Non-blocking observations recorded in the storyboard document."""
    warnings: list[str] = []
    scenes = plan.spec.scenes

    if plan.beats and any(beat.role in LEGACY_BEAT_ROLES for beat in plan.beats):
        warnings.extend(
            issue + " (legacy beat vocabulary; full coverage not required)"
            for issue in _beat_coverage_issues(plan)
            if issue.startswith("scenes not carried")
        )

    if is_legacy_plan(plan):
        unshot = [scene.scene_id for scene in scenes if scene.shot is None]
        if unshot:
            warnings.append(
                f"{len(unshot)} scene(s) have no shot plan: {unshot[:5]}"
            )

    unfallback = [
        scene.scene_id for scene in scenes
        if scene.type == "blender_3d" and scene.fallback_family is None
    ]
    if unfallback:
        warnings.append(
            "blender_3d scenes without a fallback_family: " f"{unfallback[:5]}"
        )

    if all(scene.narration is None for scene in scenes):
        warnings.append(
            "narration is not bound to scenes; audio will be allocated by "
            "scene duration weighting"
        )

    if target_seconds:
        total = sum(scene.duration_seconds for scene in scenes)
        drift = abs(total - target_seconds) / target_seconds
        if drift > DURATION_DRIFT_TOLERANCE:
            warnings.append(
                f"total scene duration {total:.1f}s drifts {drift:.0%} from "
                f"the {target_seconds:.1f}s target"
            )
    return warnings


def build_storyboard_document(
    plan: ProductionPlan, *, target_seconds: float | None = None
) -> dict[str, Any]:
    """Human-inspectable storyboard: the shot list joined with the story."""
    errors = storyboard_errors(plan)
    warnings = storyboard_warnings(plan, target_seconds=target_seconds)
    beats_by_scene: dict[str, list[dict[str, str]]] = {}
    for beat in plan.beats:
        for scene_id in beat.scene_ids:
            beats_by_scene.setdefault(scene_id, []).append(
                {"role": beat.role, "purpose": beat.purpose}
            )
    scenes_doc = []
    for scene in plan.spec.scenes:
        scenes_doc.append(
            {
                "scene_id": scene.scene_id,
                "family": scene.type,
                "rendering_backend": RENDERING_BACKENDS.get(
                    scene.type, "remotion"
                ),
                "duration_seconds": scene.duration_seconds,
                "transition_in": getattr(scene, "transition_in", None),
                "transition_out": getattr(scene, "transition_out", None),
                "narration": scene.narration,
                "fallback_family": getattr(scene, "fallback_family", None),
                "beats": beats_by_scene.get(scene.scene_id, []),
                "shot": scene.shot.model_dump() if scene.shot else None,
                "shot_execution": (
                    resolve_shot_execution(scene.shot).model_dump()
                    if scene.shot
                    else None
                ),
            }
        )
    return {
        "title": plan.title,
        "narration_script": plan.narration_script,
        "scene_count": len(scenes_doc),
        "total_duration_seconds": round(
            sum(scene.duration_seconds for scene in plan.spec.scenes), 3
        ),
        "beats": [
            {"role": beat.role, "purpose": beat.purpose, "scene_ids": beat.scene_ids}
            for beat in plan.beats
        ],
        "scenes": scenes_doc,
        "errors": errors,
        "warnings": warnings,
        "valid": not errors,
    }
