"""Loop Lore reference showcase specs.

Hand-authored VideoSpecs that pass the exact same strict contracts the
autonomous director produces: validated scene families, brand-token
transitions, sequential scene ids, and the 20-30 s showcase duration band.
They exist so the showcase can be rendered and QA-checked in environments
without an LLM, and as executable documentation of what the director is
expected to emit for a Loop Lore short.
"""

from __future__ import annotations

from engine.animation.scene_spec import VideoSpec

PRIMARY_TOPIC = "Why Your Brain Makes You Overthink Everything"
VARIANT_TOPIC = "Why You Forget a Name the Second You Hear It"


def overthink_spec() -> VideoSpec:
    """Primary showcase: seven distinct scene families, 29.5 s, 1080x1920."""
    return VideoSpec.model_validate(
        {
            "spec_version": "1",
            "title": PRIMARY_TOPIC,
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "scenes": [
                {
                    "type": "cinematic_hook",
                    "scene_id": "scene_001",
                    "duration_seconds": 3.5,
                    "headline": "You replayed that conversation five times.",
                    "kicker": "Here is why your brain does that.",
                    "motif": "particles",
                    "transition_in": "cut",
                    "transition_out": "light_sweep",
                },
                {
                    "type": "kinetic_type",
                    "scene_id": "scene_002",
                    "duration_seconds": 4.0,
                    "phrase": "Your brain calls it problem solving but it is actually a loop",
                    "emphasis": ["loop"],
                    "motif": "gradient",
                    "transition_in": "light_sweep",
                    "transition_out": "scale_blend",
                },
                {
                    "type": "concept_diagram",
                    "scene_id": "scene_003",
                    "duration_seconds": 5.0,
                    "layout": "radial",
                    "nodes": [
                        {"id": "thought", "label": "A thought", "role": "primary"},
                        {"id": "doubt", "label": "Doubt", "role": "tension"},
                        {"id": "recheck", "label": "Recheck", "role": "secondary"},
                        {"id": "relief", "label": "Brief relief", "role": "insight"},
                        {"id": "spiral", "label": "New questions", "role": "tension"},
                    ],
                    "edges": [
                        {"from_node": "thought", "to_node": "doubt"},
                        {"from_node": "doubt", "to_node": "recheck"},
                        {"from_node": "recheck", "to_node": "relief"},
                        {"from_node": "relief", "to_node": "spiral", "style": "tension"},
                        {"from_node": "spiral", "to_node": "doubt", "style": "dashed"},
                    ],
                    "transition_in": "scale_blend",
                    "transition_out": "mask_reveal",
                },
                {
                    "type": "process_flow",
                    "scene_id": "scene_004",
                    "duration_seconds": 5.0,
                    "steps": [
                        "Notice the thought",
                        "Question yourself",
                        "Replay the moment",
                        "Feel worse",
                    ],
                    "loop": True,
                    "transition_in": "mask_reveal",
                    "transition_out": "directional_wipe",
                },
                {
                    "type": "comparison",
                    "scene_id": "scene_005",
                    "duration_seconds": 4.5,
                    "left": {
                        "label": "Thinking",
                        "points": ["Ends in a decision", "Opens the next step"],
                    },
                    "right": {
                        "label": "Overthinking",
                        "points": ["Ends in exhaustion", "Reopens old loops"],
                    },
                    "verdict": "The difference is an ending.",
                    "transition_in": "directional_wipe",
                    "transition_out": "light_sweep",
                },
                {
                    "type": "atmospheric_metaphor",
                    "scene_id": "scene_006",
                    "duration_seconds": 3.5,
                    "label": "Forty browser tabs open, all of them the same tab.",
                    "motif": "network",
                    "transition_in": "light_sweep",
                    "transition_out": "cut",
                },
                {
                    "type": "quote_insight",
                    "scene_id": "scene_007",
                    "duration_seconds": 4.0,
                    "quote": (
                        "Overthinking is your brain trying to protect you from an "
                        "uncertain outcome with a strategy that creates more uncertainty."
                    ),
                    "attribution": "Loop Lore",
                    "kind": "insight",
                    "transition_in": "cut",
                    "transition_out": "cut",
                },
            ],
        }
    )


def name_forgetting_spec() -> VideoSpec:
    """Variant showcase: same brand system, second topic, 24 s, 1080x1920."""
    return VideoSpec.model_validate(
        {
            "spec_version": "1",
            "title": VARIANT_TOPIC,
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "scenes": [
                {
                    "type": "cinematic_hook",
                    "scene_id": "scene_001",
                    "duration_seconds": 3.5,
                    "headline": "Their name was gone before the handshake ended.",
                    "kicker": "The forgetting is not your memory.",
                    "motif": "light_rays",
                    "transition_in": "cut",
                    "transition_out": "mask_reveal",
                },
                {
                    "type": "concept_diagram",
                    "scene_id": "scene_002",
                    "duration_seconds": 4.5,
                    "layout": "layered",
                    "nodes": [
                        {"id": "attention", "label": "Your attention", "role": "primary"},
                        {"id": "name", "label": "The name", "role": "secondary"},
                        {"id": "working_memory", "label": "Working memory", "role": "insight"},
                        {"id": "where_is_phone", "label": "Where your phone is", "role": "tension"},
                    ],
                    "edges": [
                        {"from_node": "attention", "to_node": "name"},
                        {"from_node": "name", "to_node": "working_memory"},
                        {"from_node": "working_memory", "to_node": "where_is_phone", "style": "tension"},
                    ],
                    "transition_in": "mask_reveal",
                    "transition_out": "scale_blend",
                },
                {
                    "type": "kinetic_type",
                    "scene_id": "scene_003",
                    "duration_seconds": 4.0,
                    "phrase": "Working memory holds about four things at once",
                    "emphasis": ["four"],
                    "motif": "orbit",
                    "transition_in": "scale_blend",
                    "transition_out": "directional_wipe",
                },
                {
                    "type": "process_flow",
                    "scene_id": "scene_004",
                    "duration_seconds": 4.5,
                    "steps": [
                        "You hear the name",
                        "Attention jumps elsewhere",
                        "The trace decays",
                        "Panic at recall",
                    ],
                    "loop": False,
                    "transition_in": "directional_wipe",
                    "transition_out": "light_sweep",
                },
                {
                    "type": "infographic",
                    "scene_id": "scene_005",
                    "duration_seconds": 4.0,
                    "headline": "Where new names go",
                    "metrics": [
                        {
                            "label": "Working memory slots",
                            "value": "4",
                            "detail": "Names compete with everything else",
                        },
                        {
                            "label": "Trace decay",
                            "value": "~15s",
                            "detail": "Without rehearsal or meaning",
                        },
                        {
                            "label": "The fix",
                            "value": "1",
                            "detail": "Use the name within ten seconds",
                        },
                    ],
                    "transition_in": "light_sweep",
                    "transition_out": "cut",
                },
                {
                    "type": "quote_insight",
                    "scene_id": "scene_006",
                    "duration_seconds": 3.5,
                    "quote": "A name you never connected is a name you never stored.",
                    "kind": "insight",
                    "transition_in": "cut",
                    "transition_out": "cut",
                },
            ],
        }
    )


SHOWCASE_SPECS: dict[str, callable] = {
    "overthinking": overthink_spec,
    "name_forgetting": name_forgetting_spec,
}


# One spoken sentence per scene, in order; the audio allocator maps sentences
# to scenes weighted by duration, so a 1:1 script guarantees scene alignment.
SHOWCASE_NARRATION: dict[str, str] = {
    "overthinking": (
        "You replayed that conversation five times tonight. "
        "Your brain calls it problem solving, but it is actually a loop. "
        "One thought breeds doubt, doubt forces a recheck, and relief opens new questions. "
        "Notice the thought, question yourself, replay the moment, feel worse, repeat. "
        "Thinking ends in a decision, while overthinking ends in exhaustion. "
        "Like forty browser tabs open, all of them the same tab. "
        "Overthinking protects you from uncertainty by creating more of it."
    ),
    "name_forgetting": (
        "Their name was gone before the handshake ended. "
        "Attention is a spotlight, and yours jumped somewhere else. "
        "Working memory holds about four things at once. "
        "You hear the name, attention jumps, and the trace decays. "
        "New names compete with everything else you are holding. "
        "A name you never connected is a name you never stored."
    ),
}
