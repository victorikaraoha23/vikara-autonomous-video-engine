# The AI director

The director (`engine/director/`) turns a brief or script into a validated
`ProductionPlan`. Every model response is parsed and Pydantic-validated;
malformed output gets one bounded repair re-prompt with the validation errors,
then fails permanently (`DirectorError`) — retrying the same prompt with the
same model cannot fix a schema violation.

## Creative pipeline

The system prompt runs a three-stage pipeline, not a slide generator:

1. **Understand** — `ContentUnderstanding`: subject, thesis, audience,
   1-5 takeaways, 2-8 emotional-arc beats, 0-5 claims worth fact-checking.
2. **Design the arc** — `NarrativeStructure` and `NarrativeBeat`s binding
   story roles to scene ids. Beat roles come from a fixed vocabulary:
   `hook, curiosity, context, conflict, escalation, revelation, explanation,
   reflection, resolution, cta` — the director uses the beats the story
   actually has. Every scene id must be covered by exactly one beat; plans
   using the legacy `development` / `key_insight` roles keep validating with
   incomplete coverage downgraded to a warning.
3. **Choose treatment per beat** — pick a scene family for each narrative
   function. The prompt explicitly forbids mapping sentences onto title
   cards and includes the complete per-family JSON contract
   (`FAMILY_CONTRACT`) so the model emits exactly the payload shapes the
   validators accept.

Storyboard composition rule: no three or more consecutive scenes of the same
motion-graphics family (legacy `remotion_typography` sequences are exempt so
stored plans keep validating), and no five consecutive scenes with the same
`shot_type`.

## Shot plans and narration binding

Every scene carries optional-but-director-required storytelling metadata
(additive fields, so stored specs keep validating):

- `shot` — the shot plan: `shot_type` (establishing / wide / medium /
  close_up / insert / abstract), `camera_movement` (static / push_in /
  pull_back / pan_left / pan_right / tilt_up / tilt_down / drift), framing,
  subject, subject action, environment, environment action, background
  action, `lighting_direction`, `color_treatment` — all constrained
  vocabulary — and a required `intent`: the visual concept the shot
  communicates. Camera movement must reinforce meaning (push in for
  realisations, pull back to reveal context, hold static for weight).
- `narration` — the exact narration text the scene covers. Bindings across
  all scenes, in order, must reconstruct `narration_script` word for word:
  no omissions, overlaps, or reordering. A plan with no bindings at all is
  still valid (audio is then allocated by scene-duration weighting).
- `fallback_family` (blender_3d scenes only) — the 2D family to use if the
  3D scene cannot render.
- `fallback_scene` (blender_3d scenes only) — an optional complete 2D family
  scene used verbatim when the 3D render fails; its `type` must equal
  `fallback_family`. The pipeline rewrites the fallback's scene id and
  duration to match the parent scene, so the timeline is unchanged.

The rendering pipeline consumes both: before any scene renders, it fails
clearly if Blender is unavailable and a blender_3d scene has no declared
fallback; during rendering, a Blender failure with a declared fallback renders
the 2D alternative and records the substitution (renderer string,
`fallback_from`, and failure reason) in the job manifest instead of silently
degrading. A Blender failure without a declared fallback still fails the job.

## Sound direction

Two mechanisms connect sound to the story; both are additive optional scene
metadata.

- `audio_events` (every scene type) — declared accents `{event, at}` where
  `event` is `whoosh`, `tick`, or `impact` and `at` is a fraction of the scene
  duration, so accents stay aligned when durations change. Declared events
  replace the automatic scene-type accents for that scene: the director binds
  each accent to a concrete visual moment instead of the renderer guessing
  from the scene type. At most 6 per scene; intentional silence is correct.
- Music intensity follows the narrative beats: the worker maps each scene's
  beat role to a bed multiplier (escalation 1.35, revelation 1.2, hook 1.25,
  conflict 1.1, cta 1.1, key_insight 1.15; context and explanation 0.9,
  reflection 0.85), applied as frame-evaluated volume automation on the
  procedural music bed. Baseline mix loudness safeguards (loudnorm −16 LUFS,
  true peak −1 dBTP, limiter) are unchanged, and jobs without beat
  information keep the flat bed.

## Structural storyboard gate

`engine/director/storyboard_check.py` enforces story-level rules during plan
validation (so the bounded repair loop can fix them before any asset is
generated): beat coverage, shot-type diversity, and a narration-fit check
(bound text estimated at 2.6 words/second must fit the scene even at the
1.35x tempo ceiling). After validation the worker writes an inspectable
`storyboard.json` beside the job — the shot list joined with beats,
narration bindings, rendering backends, and any warnings — before the
assets stage starts.

## Brand and tokens

The director works from the versioned brand system
(`engine/creative/`, `load_brand("loop_lore", "1")`): palette semantic roles,
typography scale, safe areas, motion timings, and the transition vocabulary.
The model never invents colors or fonts; renderers read brand tokens only.
The Visual Bible lives at `engine/creative/brands/loop_lore/v1/bible.md`.

## Calls and attribution

Every LLM call is timed and recorded with a purpose (`storyboard`,
`revision`, `scene_repair`, `creative_review`) plus token usage — see
`docs/observability.md` and `GET /v1/metrics`.

## Repair vs revision

- **Schema repair** (`Director._generate`): re-prompt with validation errors,
  bounded by `VIKARA_DIRECTOR_REPAIR_ATTEMPTS`.
- **Scene repair** and **full replan** after creative QA are handled by the
  revision system — see `docs/revision.md`.
