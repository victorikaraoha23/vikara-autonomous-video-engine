"""Shot-plan execution contract: from director language to executable actions.

A ShotPlan carries both constrained vocabularies (shot type, camera movement,
lighting, color treatment — always executable) and short free-text direction
(subject, subject action, environment action, background action). Free text
is never executed directly: it is resolved against explicit keyword maps into
the action vocabularies the renderer implements. Requests that cannot be
resolved are reported in ``unsupported`` so validation can surface them —
they are never silently ignored, and never reach the renderer as raw strings.

The renderer (remotion/src/lib/shotContract.ts) mirrors these vocabularies
and keyword maps; tests on both sides keep them aligned.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from engine.animation.families import ShotPlan

SubjectAction = Literal[
    "idle",
    "walking",
    "running",
    "hesitating",
    "reaching",
    "turning",
    "pointing",
    "presenting",
    "thinking",
    "celebrating",
]
EnvironmentAction = Literal["static", "receding", "expanding", "looping"]
BackgroundAction = Literal["none", "drifting", "pulsing", "converging"]

# Resolution priority: expressive and interaction cues outrank locomotion, so
# phrases like "pauses mid-step" resolve to hesitating, not walking.
SUBJECT_ACTION_RESOLUTION_ORDER: tuple[str, ...] = (
    "hesitating",
    "pointing",
    "presenting",
    "thinking",
    "celebrating",
    "reaching",
    "turning",
    "running",
    "walking",
    "idle",
)
SUBJECT_ACTIONS: tuple[str, ...] = (
    "idle",
    "walking",
    "running",
    "hesitating",
    "reaching",
    "turning",
    "pointing",
    "presenting",
    "thinking",
    "celebrating",
)
ENVIRONMENT_ACTIONS: tuple[str, ...] = ("static", "receding", "expanding", "looping")
BACKGROUND_ACTIONS: tuple[str, ...] = ("none", "drifting", "pulsing", "converging")

SUBJECT_ACTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "walking": (
        "walk", "walks", "walking", "cross", "crosses", "crossing", "step",
        "steps", "pace", "paces", "wander", "wanders", "wandering", "advance",
        "advances", "approach", "approaches", "moves through", "moving through",
        "move through", "traverses", "traverse", "enters", "enter", "follows",
        "follow",
    ),
    "running": (
        "run", "runs", "running", "sprint", "sprints", "sprinting",
        "dash", "dashes", "dashing", "rush", "rushes", "rushing",
        "hurries", "hurry", "hurrying", "charges", "charge", "charging",
        "flees", "flee", "fleeing", "chases", "chase", "chasing",
    ),
    "hesitating": (
        "hesitat", "hesitates", "hesitating", "pause", "pauses", "pausing", "waver", "wavers",
        "falter", "falters", "stalls", "stall", "stops", "stop", "freezes",
        "freeze", "holds back", "holding back", "reluctan", "stands still",
        "stands frozen", "frozen", "stuck", "paralyz", "paralys",
    ),
    "pointing": (
        "point", "points", "pointing", "points at", "indicates", "indicate",
        "gestures at", "gesture at", "draws attention", "signals", "signal",
    ),
    "presenting": (
        "present", "presents", "presenting", "showcase", "showcases",
        "showcasing", "introduces", "introduce", "introducing", "addresses",
        "address", "greets", "greet", "greeting", "welcomes", "welcome",
        "lays out", "lays it out",
    ),
    "thinking": (
        "think", "thinks", "thinking", "ponder", "ponders", "pondering",
        "wonder", "wonders", "wondering", "consider", "considers",
        "considering", "muse", "muses", "musing", "daydream", "daydreams",
        "realiz", "realis", "has an idea", "gets an idea",
    ),
    "celebrating": (
        "celebrat", "cheer", "cheers", "cheering", "cheered", "fist pump",
        "victor", "triumph", "hooray", "jumps for joy", "jumping for joy",
        "excited", "excitement", "throws arms up", "throws his arms up",
        "throws her arms up",
    ),
    "reaching": (
        "reach", "reaches", "reaching", "touch", "touches", "touching", "grab",
        "grabs", "grasp", "grasps", "takes", "take", "picks up", "pick up",
        "extend", "extends", "holds", "holding", "lifts", "lift", "opens",
        "open",
    ),
    "turning": (
        "turn", "turns", "turning", "look", "looks", "looking", "look",
        "glance", "glances", "glancing", "face", "faces", "facing", "spin",
        "spins", "looks back", "turn away", "turns away", "look around",
        "looks around", "watches", "watching", "stares", "staring",
    ),
    "idle": (
        "stand", "stands", "standing", "idle", "waits", "wait", "waiting",
        "remains", "remain", "sits", "sitting", "rests", "resting", "still",
        "centered", "centred",
    ),
}

ENVIRONMENT_ACTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "receding": (
        "reced", "retreat", "retreats", "pull away", "pulls away", "pulling away",
        "moves away", "move away", "moves past", "shrinks", "shrink", "fade back",
        "fades back", "falls away", "falls behind", "scrolls past", "travels past",
    ),
    "expanding": (
        "expand", "expands", "expanding", "grow", "grows", "growing", "multiply",
        "multiplies", "multiplying", "widen", "widens", "widening", "opens up",
        "opens outward", "spread", "spreads", "spreading", "swell", "swells",
        "inflates", "stretches",
    ),
    "looping": (
        "loop", "loops", "looping", "repeat", "repeats", "repeating", "circle",
        "circles", "circling", "circular", "cycle", "cycles", "cycling", "returns",
        "return", "spirals", "spiral", "revolve", "revolves", "spins around",
        "wraps around", "endless",
    ),
    "static": (
        "static", "still", "fixed", "motionless", "frozen", "unchanging",
        "holds still", "remains", "steadily", "steady",
    ),
}

BACKGROUND_ACTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "none": (),
    "drifting": (
        "drift", "drifts", "drifting", "float", "floats", "floating", "particle",
        "particles", "dust", "motes", "wanders", "wandering", "circulate",
        "circulating", "suspended",
    ),
    "pulsing": (
        "pulse", "pulses", "pulsing", "throb", "throbs", "throbbing", "breath",
        "breathes", "breathing", "flicker", "flickers", "flickering", "beat",
        "beats", "beating", "heartbeat", "rhythm", "rhythmic", "undulate",
    ),
    "converging": (
        "converge", "converges", "converging", "gather", "gathers", "gathering",
        "focus", "focuses", "focusing", "close in", "closes in", "closing in",
        "narrow", "narrows", "narrowing", "funnel", "funnels", "funneling",
        "draws toward", "drawn toward", "pulls toward", "pulling toward",
    ),
}

_WORD_SPLIT = re.compile(r"[^a-z0-9']+")


def _matches(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = text.lower()
    for keyword in keywords:
        if " " in keyword:
            if keyword in lowered:
                return True
        else:
            for token in _WORD_SPLIT.split(lowered):
                if token.startswith(keyword):
                    return True
    return False


def _resolve_action(
    text: str,
    keywords: dict[str, tuple[str, ...]],
    default: str,
    field_name: str,
    order: tuple[str, ...],
    unsupported: list[str],
) -> str:
    if not text.strip():
        return default
    for action in order:
        if _matches(text, keywords[action]):
            return action
    unsupported.append(
        f"{field_name} {text!r} has no supported action mapping; "
        f"supported actions: {', '.join(order)}"
    )
    return default


class ShotExecution(BaseModel):
    """The renderer-executable actions resolved from a ShotPlan."""

    shot_type: str = "medium"
    camera_movement: str = "static"
    lighting_direction: str = "ambient"
    color_treatment: str = "neutral"
    subject_action: SubjectAction = "idle"
    environment_action: EnvironmentAction = "static"
    background_action: BackgroundAction = "none"
    unsupported: list[str] = Field(default_factory=list)


def resolve_shot_execution(shot: ShotPlan) -> ShotExecution:
    """Resolve a ShotPlan into constrained actions plus unsupported requests."""
    unsupported: list[str] = []
    subject_action = _resolve_action(
        shot.subject_action,
        SUBJECT_ACTION_KEYWORDS,
        "idle",
        "subject_action",
        SUBJECT_ACTION_RESOLUTION_ORDER,
        unsupported,
    )
    environment_action = _resolve_action(
        shot.environment_action,
        ENVIRONMENT_ACTION_KEYWORDS,
        "static",
        "environment_action",
        ENVIRONMENT_ACTIONS,
        unsupported,
    )
    background_action = _resolve_action(
        shot.background_action,
        BACKGROUND_ACTION_KEYWORDS,
        "none",
        "background_action",
        BACKGROUND_ACTIONS,
        unsupported,
    )
    return ShotExecution(
        shot_type=shot.shot_type,
        camera_movement=shot.camera_movement,
        lighting_direction=shot.lighting_direction,
        color_treatment=shot.color_treatment,
        subject_action=subject_action,  # type: ignore[arg-type]
        environment_action=environment_action,  # type: ignore[arg-type]
        background_action=background_action,  # type: ignore[arg-type]
        unsupported=unsupported,
    )


def shot_execution_errors(plan) -> list[str]:
    """Shot plans whose requests the renderer cannot execute (new plans only)."""
    errors: list[str] = []
    for scene in plan.spec.scenes:
        if scene.shot is None:
            continue
        execution = resolve_shot_execution(scene.shot)
        for issue in execution.unsupported:
            errors.append(f"{scene.scene_id}: {issue}")
    return errors
