"""Named director formats: content-shape presets for the planning prompts.

A format bundles a target-length default, per-scene duration bounds, and a
prompt guidance block that shapes the narrative arc. The structural storyboard
gate stays format-agnostic — the narration-fit check already enforces pacing
mechanically — so formats only steer the director's creative choices.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DirectorFormat:
    name: str
    default_target_seconds: float
    min_scene_seconds: float
    max_scene_seconds: float
    guidance: str


SHORT_EXPLAINER_GUIDANCE = """\
This is a vertical short explainer in the stickman-gag tradition:
- Arc: setup -> escalation -> punchline -> end on a question to the viewer. \
One gag, one idea, nothing decorative.
- 2.0-4.0 second scenes; the whole video lands in the 20-60 second range.
- Every scene is ONE drawable visual concept: a stickman in a meaningful pose, \
a staged pair interacting, or a single-frame metaphor. Nothing else on screen.
- Keep one character "style" for the whole video ("stickman" reads best here).
- Speech bubbles are punchlines only: 2-8 words, one per scene at most.
- Narration at a calm 130-150 words per minute; about 6-10 words per scene. \
The narration adds context the picture cannot show; it never describes the \
picture.
- Sound accents are earned, not sprinkled: boing for cartoon impacts, pop for \
a bubble or object appearing, ding when the insight lands. Silence is fine.
- The final scene asks the viewer a question (the cta beat)."""

FORMATS: dict[str, DirectorFormat] = {
    "standard": DirectorFormat(
        name="standard",
        default_target_seconds=30.0,
        min_scene_seconds=2.0,
        max_scene_seconds=8.0,
        guidance="",
    ),
    "short_explainer": DirectorFormat(
        name="short_explainer",
        default_target_seconds=45.0,
        min_scene_seconds=2.0,
        max_scene_seconds=4.0,
        guidance=SHORT_EXPLAINER_GUIDANCE,
    ),
}

FORMAT_NAMES: tuple[str, ...] = tuple(FORMATS)


def get_format(name: str) -> DirectorFormat:
    try:
        return FORMATS[name]
    except KeyError:
        raise ValueError(
            f"Unknown director format: {name!r}; supported formats: "
            f"{', '.join(FORMAT_NAMES)}"
        ) from None


def format_guidance_block(name: str, target_seconds: float) -> str:
    """The prompt fragment for this format; empty for the default format."""
    fmt = get_format(name)
    if not fmt.guidance:
        return ""
    return (
        f"\nFormat preset: {fmt.name} (target about {target_seconds:.0f} seconds, "
        f"scenes {fmt.min_scene_seconds:.1f}-{fmt.max_scene_seconds:.1f} seconds)\n"
        f"{fmt.guidance}\n"
    )
