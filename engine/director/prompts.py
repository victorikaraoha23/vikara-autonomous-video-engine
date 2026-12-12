"""Prompt construction for the AI director.

Prompts state the exact JSON contract the director must return. The contract
mirrors the Pydantic schemas; anything outside it is rejected during
validation, so the model can never introduce executable behaviour.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

FAMILY_CONTRACT = """\
2D scene families (choose by narrative function, never for decoration):
- character_scene: {"type": "character_scene", "label": "optional <=120 chars", "character": {"archetype": "figure" | "shadow" | "outline", "style": "flat_cartoon" | "stickman", "stage_position": "left" | "center" | "right", "pose": "standing" | "sitting" | "hunched", "action": "idle" | "walking" | "running" | "hesitating" | "reaching" | "turning" | "pointing" | "presenting" | "thinking" | "celebrating", "accent_role": "accent_primary" | "accent_secondary" | "support_cyan" | "semantic_tension" | "semantic_insight", "accented": optional true for THE one figure that matters on this screen (solid accent head; at most one per scene)}, "characters": optional list of 2-3 character objects with the same fields and UNIQUE stage positions (for interactions: one pointing at the other, one presenting to the other; each character keeps its archetype across scenes), "speech_bubble": optional <=80 chars, the character's spoken line rendered as a pop-in bubble (short and punchy: 2-8 words), "system_line": optional true to stand figures on a drawn ground line (the system line), "joined_hands": optional true (stickman only, 2+ figures) to clasp adjacent hands into one continuous curve — a deal, a chain, a connection, "accent_pulse": optional true (requires "system_line") to run the accent along the ground line so change visibly travels and each figure reacts as it passes, "environment": optional {"kind": "room" | "corridor" | "maze" | "abstract" | "memory", "motion": "static" | "receding" | "expanding" | "looping", "intensity": <0.0-1.0>}, "prop": "none" | "door" | "clock" | "mirror"} (a person living the story moment: hesitation, avoidance, temptation, relief. The SAME archetype is the SAME person: keep it consistent across scenes, and keep "style" consistent for the whole video — "stickman" is the minimal ink-line explainer look, "flat_cartoon" the filled-character look. Actions carry meaning: "running" = urgency or escape, "pointing" = directing attention, "presenting" = showing or introducing, "thinking" = weighing or realizing, "celebrating" = payoff or relief. "shadow" = the anxious self, "outline" = memory or absence. The environment carries the mood; motion must mean something: receding = moving through, expanding = growing pressure, looping = trapped in a cycle.)
- environment_scene: {"type": "environment_scene", "label": "optional <=120 chars", "environment": {"kind": "room" | "corridor" | "maze" | "abstract" | "memory", "motion": "static" | "receding" | "expanding" | "looping", "intensity": <0.0-1.0>}} (the space itself tells the story: a corridor that loops, a maze of options, a room expanding with anxiety. Use when no character is needed and the space says it all.)
- documentary_vignette: {"type": "documentary_vignette", "label": "optional <=120", "keyword_label": "UPPERCASE 2-4 words, the chapter title", "environment": "field" | "forest" | "camp" | "cave" | "winter" | "river", "figures": [1-5 of {"action": same action vocabulary as character_scene, "pose": "standing" | "sitting" | "hunched", "garment": "hide" | "none"}], "props": optional list of up to 2 of "fire" | "tent" | "basket" | "rock" | "tree" | "spear"} (one hand-drawn vignette of a history documentary: ink figures acting out a moment in a flat warm-coloured world under an uppercase keyword label. 16:9 or 9:16 follows the plan's width/height.)
- cinematic_hook: {"type": "cinematic_hook", "headline": "<=120 chars, striking statement", "kicker": "optional <=120", "motif": "orbit" | "particles" | "light_rays"}
- kinetic_type: {"type": "kinetic_type", "phrase": "<=160 chars", "emphasis": ["words that appear in phrase"], "motif": "gradient" | "waves" | "orbit"}
- concept_diagram: {"type": "concept_diagram", "title": "optional", "layout": "horizontal_flow" | "radial" | "layered", "nodes": [{"id": "lowercase_id", "label": "<=60", "role": "primary" | "secondary" | "insight" | "tension"}], "edges": [{"from_node": "id", "to_node": "id", "style": "solid" | "dashed" | "tension"}]} (2-8 nodes; every node reachable; no self or duplicate edges)
- process_flow: {"type": "process_flow", "steps": ["<=80 chars x2-6, unique"], "loop": true for feedback cycles}
- comparison: {"type": "comparison", "left": {"label": "<=40", "points": ["<=90 x1-3"]}, "right": {"label": "<=40", "points": ["<=90 x1-3"]}, "verdict": "optional <=140"}
- quote_insight: {"type": "quote_insight", "quote": "<=220 chars", "attribution": "optional <=80", "kind": "quote" | "insight"}
- atmospheric_metaphor: {"type": "atmospheric_metaphor", "label": "<=120 chars", "motif": "waves" | "orbit" | "particles" | "light_rays" | "geometric" | "network"} ("network" = animated neural connections: use for thinking, memory, attention, or any mind metaphor)
- infographic: {"type": "infographic", "headline": "optional <=120", "metrics": [{"label": "<=40", "value": "<=12", "detail": "optional <=90"}]} (1-4 metrics)
Every 2D scene also needs: "scene_id" (scene_001, ... sequential), "duration_seconds" (0-60), "transition_in" and "transition_out" (one of "cut", "directional_wipe", "mask_reveal", "scale_blend", "light_sweep").

Shot plan (required for every scene; communicate the story through the shot, not through text):
"shot": {"shot_type": "establishing" | "wide" | "medium" | "close_up" | "insert" | "abstract",
         "camera_movement": "static" | "push_in" | "pull_back" | "pan_left" | "pan_right" | "tilt_up" | "tilt_down" | "drift",
         "framing": "<=200 chars, how the subject fills the frame",
         "subject": "<=200 chars, what the shot is about",
         "subject_action": "<=200 chars, what the subject does",
         "environment": "<=200 chars, where the shot takes place",
         "environment_action": "<=200 chars, how the environment changes",
         "background_action": "<=200 chars, what happens behind the subject",
         "lighting_direction": "front" | "side" | "back_light" | "top" | "under" | "ambient",
         "color_treatment": "neutral" | "warm_accent" | "cold_accent" | "high_contrast" | "muted" | "signature_accent",
         "intent": "3-300 chars, the visual concept: what this shot communicates about the story"}

Narration binding (required for every scene): "narration" holds the EXACT sentence(s) from narration_script this scene covers. The bindings across all scenes, in scene order, must reconstruct narration_script word for word: no omitted text, no overlaps, no reordered sentences.

Optional sound accents per scene: "audio_events": [{"event": "whoosh" | "tick" | "impact" | "boing" | "pop" | "ding", "at": <0-1 fraction of the scene where the accent lands>}]. Declare at most 4, and only where the accent reinforces a concrete visual moment (a door opening, a diagram node connecting, a revelation landing; "boing" for cartoon impacts/bounces, "pop" for a speech bubble or object appearing, "ding" for an insight or success landing). Declared events replace the automatic scene-type accents for that scene, so declare the transition accent too when the scene entrance needs one. Never decorate every scene; intentional silence is correct.

Music intensity follows the narrative beats automatically: escalation and revelation raise the bed, reflection and context lower it. Do not compensate for this in scene design.

Do not place the same 2D family three or more times in a row, and do not use the same shot_type five or more times in a row; vary treatments on purpose. Movement must reinforce meaning: push in for realisations, pull back to reveal context, hold static for weight.
Visual balance rules:
- Use kinetic_type at most once per storyboard; it is a punctuation beat, not a
  default. Text-only scenes are forbidden otherwise.
- Prefer visual storytelling families: character_scene, environment_scene,
  concept_diagram, process_flow, comparison, and atmospheric_metaphor should
  carry most of the video. Character and environment scenes make the story
  feel lived-in; diagrams explain; typography only punctuates.
- Back-to-back scenes must use different families AND different motifs.
- Every scene must visualise its idea with a distinct animated anchor (diagram,
  flow, panels, or atmospheric motif); never a plain text card."""


UNDERSTANDING_CONTRACT = """\
"content_understanding": {
  "subject": "what this is about, <=200",
  "thesis": "the central claim, <=500",
  "audience": "who this is for and the intended outcome, <=500",
  "takeaways": ["1-5 distinct things the viewer must remember, <=200 each"],
  "emotional_arc": ["2-8 short beat labels, e.g. curiosity, tension, relief"],
  "claims_to_verify": ["factual claims worth checking, 0-5, <=200 each"]
},
"narrative": {
  "hook": "the opening attention grab, <=300",
  "context": "what the viewer needs first, <=500",
  "development": ["0-6 middle beats, <=200 each"],
  "key_insight": "the one discovery that lands, <=300",
  "resolution": "how the tension resolves, <=300",
  "cta": "optional call to action, <=200"
},
"beats": [
  {"role": "hook" | "curiosity" | "context" | "conflict" | "escalation" | "revelation" | "explanation" | "reflection" | "resolution" | "cta",
   "scene_ids": ["every scene id must be covered by exactly one beat"], "purpose": "what this beat achieves, <=300"}
],"""


JSON_CONTRACT = """\
Return ONLY one JSON object, no prose and no markdown fences, with exactly this shape:

{
  "title": "short video title, max 120 characters",
  "brief": "one-paragraph creative brief, max 2000 characters",
  "audience": "target audience and intended outcome, max 500 characters",
  "narration_script": "the full narration text, max 12000 characters",
  "content_understanding": { ... },
  "narrative": { ... },
  "beats": [ ... ],
  "spec": {
    "spec_version": "1",
    "title": "video title, max 200 characters",
    "width": <even integer, 64-4096>,
    "height": <even integer, 64-4096>,
    "fps": <one of 24, 25, 30, 60>,
    "scenes": [
      {
        "type": "remotion_typography",
        "scene_id": "scene_001",
        "duration_seconds": <float, >0 and <=60>,
        "title": "on-screen text, 1-300 characters",
        "subtitle": "optional on-screen subtitle, max 300 characters",
        "background": "dark" | "light" | "gradient",
        "animation": "fade_up" | "typewriter" | "zoom"
      },
      {
        "type": "blender_3d",
        "scene_id": "scene_002",
        "duration_seconds": <float, >0 and <=60>,
        "template": "abstract_object_animation" | "thought_loop" | "neural_network" | "maze" | "time_perception",
        "visual_goal": "what the 3D scene should convey, 3-500 characters",
        "background_role": "background_base" | "background_charcoal" | "background_ink" | "surface_purple",
        "objects": [
          {
            "asset_id": "lowercase_or_underscore_id",
            "geometry": "torus_knot" | "icosphere" | "cube" | "cylinder",
            "position": [0.0, 0.0, 0.0],
            "scale": <float, >0 and <=100>,
            "color_role": "accent_primary" | "accent_secondary" | "accent_tertiary" | "support_cyan" | "support_blue" | "semantic_insight" | "semantic_tension" | "text_primary",
            "spin": "none" | "clockwise" | "counter_clockwise"
          }
        ],
        "camera": {
          "movement": "static" | "dolly_in" | "orbit",
          "start_distance": <float, >0 and <=100>,
          "end_distance": <float, >0 and <=100>
        },
        "fallback_family": "cinematic_hook" | "concept_diagram" | "process_flow" | "comparison" | "quote_insight" | "atmospheric_metaphor" | "infographic" | "character_scene" | "environment_scene" (2D family used if this 3D scene cannot render),
        "fallback_scene": <optional complete 2D family scene object; its "type" must equal "fallback_family"; rendered verbatim (with this scene's id and duration) only when the 3D render fails>,
        "lighting": {
          "preset": "studio_soft" | "cinematic_dark" | "bright_ambient",
          "key_light_energy": <float, >0 and <=100000>
        },
        "render": {
          "engine": "CYCLES" | "BLENDER_WORKBENCH",
          "samples": <integer, 1-4096>
        }
      }
    ]
  }
}

{UNDERSTANDING_CONTRACT}

{FAMILY_CONTRACT}

Hard constraints:
- scene_id must match scene_001, scene_002, ... sequentially and uniquely.
- width and height must be EVEN integers between 64 and 4096.
- fps must be exactly one of 24, 25, 30, 60.
- 1 to 24 scenes total; sum of duration_seconds should match the target length.
- Every scene needs a "shot" plan and a "narration" binding; the bindings must
  reconstruct narration_script exactly, in order.
- beat roles come from the fixed vocabulary; every scene id must appear in
  exactly one beat.
- Each blender_3d scene needs 1 to 10 objects. Use only semantic background_role and color_role values from the Loop Lore palette; never emit raw hex colors.
- dolly_in requires end_distance < start_distance; orbit requires them equal.
- Choose scene families by narrative function: hooks -> cinematic_hook; important
  phrases -> kinetic_type; relationships -> concept_diagram; sequences and
  cycles -> process_flow; contrasts -> comparison; discoveries -> quote_insight;
  abstract feelings -> atmospheric_metaphor (use the network motif for thinking,
  memory, and attention); a person's experience -> character_scene (keep the
  same archetype for the same character across the video); a meaningful space
  -> environment_scene; data -> infographic; floating
  cinematic objects -> blender_3d (always give it a fallback_family). Within Blender, use thought_loop for repetitive thinking, neural_network for memory or attention connections, maze for uncertainty or mental dead ends, and time_perception for subjective time. Never map script sentences onto plain title
  cards; every scene must visualise its idea.
- content_understanding, narrative, and beats are required and must reflect the
  actual content, not generic filler."""


JSON_CONTRACT = JSON_CONTRACT.replace("{UNDERSTANDING_CONTRACT}", UNDERSTANDING_CONTRACT).replace(
    "{FAMILY_CONTRACT}", FAMILY_CONTRACT
)


@dataclass
class PromptContext:
    width: int = 1920
    height: int = 1080
    fps: int = 30
    target_seconds: float = 30.0
    tone: str = ""
    format: str = "standard"

    def format_block(self) -> str:
        from engine.director.formats import format_guidance_block

        return format_guidance_block(self.format, self.target_seconds)


SYSTEM_PROMPT = """\
You are the AI director of an autonomous video-production engine. You turn a
brief or a script into a structured storyboard that a deterministic rendering
system executes. You never invent scene types, fields, or code; you fill the
given JSON contract exactly.

Work like a creative director: first understand the content (subject, thesis,
audience, takeaways), then design the narrative arc using the beat vocabulary
(hook, curiosity, context, conflict, escalation, revelation, explanation,
reflection, resolution, cta — use the beats the story actually has), then
plan each shot (shot_type, camera movement, subject, environment, action,
intent) and bind it to its exact narration sentence. Every scene must explain or advance the story; prefer diagrams and
purposeful motion over plain text cards. Prefer simple, reliable scenes over
ambitious ones you cannot fully specify. Never invent statistics, study results, clinical diagnoses, named research findings, or numerical claims. If a factual claim has no supplied source, use cautious non-numeric language and include it in claims_to_verify for later source review; do not present it as verified."""


def brief_plan_prompt(brief: str, context: PromptContext) -> str:
    tone = f"\n- Tone: {context.tone}" if context.tone else ""
    return f"""\
Create a storyboard from this creative brief.

Brief: {brief}

Delivery targets:
- Resolution: {context.width}x{context.height}
- Frame rate: {context.fps} fps
- Target length: about {context.target_seconds:.0f} seconds
- Tone: {tone or "clear and engaging"}
{context.format_block()}
{JSON_CONTRACT}"""


def script_plan_prompt(script: str, context: PromptContext) -> str:
    return f"""\
Create a storyboard from this narration script. The author's wording is
approved: preserve it VERBATIM as "narration_script". Do not rewrite the
story; split it into narrative beats and visualise each beat with the scene
family that explains it best — diagrams, flows, contrasts, insights, and
atmospheric treatments, not plain title cards.

Script:
{script}

Delivery targets:
- Resolution: {context.width}x{context.height}
- Frame rate: {context.fps} fps
- Target length: about {context.target_seconds:.0f} seconds
{context.format_block()}
{JSON_CONTRACT}"""


def revision_plan_prompt(previous_spec: dict, findings: list[str]) -> str:
    findings_text = "\n".join(f"- {finding}" for finding in findings)
    return f"""\
Revise an existing storyboard. Change ONLY what the findings require; keep
every other scene, duration, and setting identical.

QA findings:
{findings_text}

Previous spec:
{json.dumps(previous_spec, indent=2)}

Return the FULL corrected plan object (same JSON contract as before, including
title, brief, audience, narration_script, content_understanding, narrative,
beats, and spec)."""


def revision_scene_prompt(
    scene_dict: dict,
    findings: list[str],
    scene_id: str,
    width: int,
    height: int,
    fps: int,
) -> str:
    findings_text = "\n".join(f"- {finding}" for finding in findings)
    return f"""\
Repair ONE scene of an existing storyboard. QA flagged only this scene; every
other scene in the video stays exactly as it is.

Delivery: {width}x{height} @ {fps} fps.

Scene to repair (current JSON):
{json.dumps(scene_dict, indent=2)}

QA findings for this scene:
{findings_text}

Rules:
- Keep "scene_id" exactly "{scene_id}".
- Keep "duration_seconds" within one second of the original.
- Keep the same "type" unless a different family clearly serves the intent better.
- Preserve the existing "transition_in" and "transition_out" values.
- Fix only what the findings require; do not redesign the scene.

{FAMILY_CONTRACT}

Return ONLY the corrected single scene JSON object — no prose, no markdown
fences, no enclosing array."""


def repair_suffix(errors_text: str) -> str:
    return (
        "\n\nYour previous response was invalid. Fix the following problems and "
        "return the corrected JSON object only:\n"
        f"{errors_text}"
    )
