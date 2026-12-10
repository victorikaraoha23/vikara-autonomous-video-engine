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
2. **Design the arc** — `NarrativeStructure` (hook / context / development /
   key_insight / resolution / cta) and `NarrativeBeat`s binding story roles
   to scene ids.
3. **Choose treatment per beat** — pick a scene family for each narrative
   function. The prompt explicitly forbids mapping sentences onto title
   cards and includes the complete per-family JSON contract
   (`FAMILY_CONTRACT`) so the model emits exactly the payload shapes the
   validators accept.

Storyboard composition rule: no three or more consecutive scenes of the same
motion-graphics family (legacy `remotion_typography` sequences are exempt so
stored plans keep validating).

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
