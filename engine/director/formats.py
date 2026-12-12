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

HISTORY_DOCUMENTARY_GUIDANCE = """\
This is a vertical (TikTok 9:16) stickman history documentary episode:
- Niche: anthropology and prehistory told as one continuous story about \
early humans; the viewer should finish feeling smarter, not entertained-only.
- Look: hand-drawn ink figures on a warm paper world with flat muted scenery \
(documentary_vignette scenes). Never mix in dark-themed families: one light, \
clean world end to end.
- Each scene is ONE vignette: 1-5 figures doing one meaningful activity, one \
uppercase keyword_label (2-4 words, e.g. THE FIRST TOOLS, HARSH WINTER). \
The label is the scene's title, not a sentence.
- Arc: hook (a concrete person, not a topic) -> context chapters -> a \
turning point -> what it meant for us -> a closing question. \
Chapters feel like pages of an illustrated book.
- 5.0-8.0 second scenes; 45-100 seconds total. Narration at 130-150 wpm, \
warm and curious; about 14-24 words per scene. Narration adds meaning the \
drawing cannot show; never describe the picture.
- Props come from the scene's world (fire, tent, basket, spear); at most two \
per scene. One idea per screen; empty space is part of the style.
- The final scene hands the viewer a question worth answering in comments."""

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
    "history_documentary": DirectorFormat(
        name="history_documentary",
        default_target_seconds=90.0,
        min_scene_seconds=5.0,
        max_scene_seconds=8.0,
        guidance=HISTORY_DOCUMENTARY_GUIDANCE,
    ),
}

FORMAT_NAMES: tuple[str, ...] = tuple(FORMATS)

SINGLE_FAMILY_FORMATS: frozenset[str] = frozenset({"history_documentary"})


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
