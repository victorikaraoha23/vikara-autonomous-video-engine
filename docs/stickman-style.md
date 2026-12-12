# Stickman explainer style guide

How the engine produces stickman animated explainer videos, and the research-backed content rules the director should follow.

## Why stickman explainers work

- **The look is the brand.** A circle head and five ink lines are recognizable from a single frame; the same figure carries psychology, money, history, and "why does this happen" topics across an entire channel.
- **Dual coding.** Narration + a drawing that appears with it process through separate channels; whiteboard-style sequential reveal measurably outperforms talking-head delivery for recall.
- **Cognitive load.** One new visual element per beat respects working-memory limits; a fully rendered scene appearing at once forces the viewer to scan.
- **Cheap to produce, hard to fake personality.** The minimal art puts all the weight on writing, timing, and posing — which is exactly what the engine can control deterministically.

## Visual rules (renderer contract)

1. **One visual idea per scene.** A stickman scene shows one concept: one character in one meaningful pose, at most one prop. Never decorate.
2. **Ink-line figures.** `style: "stickman"` renders the character as thin ink strokes on a transparent body — circle head, line limbs, visible contact shadow. Keep the style consistent across the whole video; mixing styles reads as different channels.
3. **Poses carry the meaning.** Available actions map to story functions:
   - `idle` — neutral presence, listening
   - `walking` — moving through a process or transition
   - `running` — urgency, escape, chasing a deadline
   - `hesitating` — avoidance, fear, the moment before a decision
   - `reaching` — temptation, desire, trying to grab something
   - `turning` — noticing, changing direction, looking back
   - `pointing` — directing the viewer's attention at the concept
   - `presenting` — introducing or showing the idea
   - `thinking` — weighing options, the realization forming
   - `celebrating` — payoff, relief, victory
4. **Single-frame metaphors beat animation.** A figure feeding coins into a broken vending machine explains the sunk-cost fallacy in one picture. Choose props and environments that make the point in a still.
5. **Archetype consistency.** The same `archetype` is the same person in every scene; `shadow` is the anxious self, `outline` is memory or absence.
6. **Interactions use staged pairs.** Pass `characters` (2–3, unique `stage_position` of `left`/`center`/`right`) for two-person beats: one `pointing` at the other, one `presenting` to the other. Figures scale down automatically as the ensemble grows. Solo scenes keep the single `character` field.
7. **Speech bubbles are punchlines, not exposition.** `speech_bubble` (≤80 chars, pop-in with a `pop` accent) holds the character's spoken line — 2–8 words, the shorter the funnier. If the line needs a comma and a subordinate clause, it belongs in the narration, not the bubble.

## Narration and pacing rules (director contract)

1. **130–150 words per minute.** Slower than conversational video, because the viewer splits attention between the narration and the drawing. The audio stage's scene-slot sync enforces the timing mechanically.
2. **One sentence = one drawable visual concept.** Every narration line must map to exactly one scene. If a sentence has two ideas, it is two scenes.
3. **Narration adds context; it never restates the picture.** "This is a stickman hesitating at a door" is a failed line. The picture shows the hesitation; the narration explains what it costs.
4. **Word budget.** ~150–300 words for a 60–90 second explainer; roughly 25–40 words per 15-second scene at the 140 wpm pace.
5. **Cut the middle, not the hook or the CTA.** When a script runs long, compress the explanation section; the opening hook and closing question are untouchable.
6. **Strategic pauses.** Leave a beat of silence after a reveal so the drawing registers — intentional silence in `audio_events` is correct.
7. **Comedic accents are earned.** Beyond the base set, `boing` lands cartoon impacts and bounces, `pop` lands a bubble or object appearing, `ding` lands an insight or success. One accent per comedic beat, never per scene.

## Format notes

- **Vertical (1080×1920) shorts:** gag-per-scene structure — setup, escalation, punchline, end on a question to the viewer. Scene budget 2–4 seconds each.
- **Long explainers:** one drawing per narration beat, sequential reveal, 4+ minutes; the beat vocabulary and storyboard gate already enforce per-beat coverage.
- **Thumbnail/channel identity:** the same stickman cutout reused across renders is what makes the channel look like one thing.

## Engine usage

Set `"style": "stickman"` on each `character` in `character_scene` specs (or let the director choose it and keep it consistent). The shot-plan subject-action keyword resolver accepts the full action vocabulary, so free-text direction like "sprints toward the exit" or "ponders the choice" resolves to `running` / `thinking` and renders as real poses.

## Format preset and pilot

`DirectorOptions(format="short_explainer")` (job request `"format": "short_explainer"`) activates the preset: 2–4 second scenes, a 20–60 second target, and the gag-arc guidance block in the planning prompt. The default `standard` format is unchanged.

The reference pilot is `examples/pilot_meeting_email.plan.json` — "Why Every Meeting Could Have Been an Email": 41.0 s, 12 scenes, all stickman, two staged-pair scenes, four speech-bubble punchlines, boing/pop/ding accents, ending on a question. It validates clean through every storyboard gate and rendered through the production pipeline (strict plan validation → TTS narration → music → SFX → scene rendering → assembly → technical QA 14/14 pass).

Render it spec-direct (no LLM needed), with an absolute output path because the renderer runs `npx` from `remotion/`:

```bash
PYTHONPATH=. VIKARA_NARRATION_PROVIDER=edge python3 - <<'PYEOF'
import json
from pathlib import Path
from engine.audio.production import plan_job_audio
from engine.director.storyboard import validate_plan
from engine.qa.technical import run_technical_qa
from engine.rendering.pipeline import render_video_spec

root = Path.cwd()
plan = validate_plan(json.loads((root / "examples/pilot_meeting_email.plan.json").read_text()))
out = root / "pilot-short-out"
out.mkdir(exist_ok=True)
roles = {sid: b.role for b in plan.beats for sid in b.scene_ids}
manifest = plan_job_audio(plan.spec, plan.narration_script, "short-pilot", out, beat_roles=roles)
audio = Path(manifest["mix"]["file"]) if manifest.get("mix") else None
result = render_video_spec(plan.spec, out, audio_path=audio, captions_path=out / "captions.srt")
print(result["probed"])
print(run_technical_qa(plan.spec, out, audio_manifest=manifest)["passed"])
PYEOF
```

## Opuscar merge: figure invariants

The stickman rig now follows the lemo-opuscar Stick-figure Explainer style
invariants, merged with the Loop Lore dark theme (paper maps to
background_base, ink to text_primary, the one accent to accent_primary):

- One curve per limb: every limb is a single quadratic curve with the joint
  as control point (bend k = 0.8); polyline limbs are gone.
- Even hose weight: one line weight per figure (8 units at full size, clamped
  while popping in); the head ring shares it.
- Head never detaches: the head rotates about the neck only.
- Pop-in spring: figures grow out of the ground with a damped spring (~18%
  overshoot), line weight growing with the figure.
- One accent, one meaning: CharacterSpec.accented gives a figure a solid
  accent head; max one per scene (model-validated).
- System line: CharacterScene.system_line stands the cast on a ground line.
- Joined hands: CharacterScene.joined_hands (stickman only, 2+ figures)
  clasps adjacent hands; the two control points are rotated onto one line
  through the clasp so the arms draw as one tangent-continuous hose.
- Accent pulse: CharacterScene.accent_pulse (requires system_line) runs the
  accent along the ground line with a round front; each figure hops as it
  passes.

Stickman ensembles render on one shared canvas (StickEnsemble) so clasps and
pulses cross figure boundaries; flat-cartoon ensembles keep per-figure
rendering.

## Vertical documentary format (history_documentary)

The `history_documentary` director format renders hand-drawn stickman history
documentary episodes in TikTok 9:16 (1080x1920) with the `documentary_vignette`
scene family: one vignette per scene, black-ink figures (hide garments in
brown) acting inside a flat, warm paper world - pale blue sky, sandy earth,
muted green hills - under a bold uppercase keyword label with a yellow accent
swash. Environments: field, forest, camp, cave, winter, river; props: fire,
tent, basket, rock, tree, spear. Figures pop in with the opuscar spring,
walk cycles run on the shared stick rig, the camera pushes in slowly, and the
bottom 380px stays clear for burned-in captions.

Plans mark themselves with `"format": "history_documentary"`, which exempts
them from the three-consecutive-composition variety rule: the whole episode
is intentionally one family, and variety comes from environments, staging,
props, and shot types instead. The reference pilot is
`examples/pilot_ancient_childhood.plan.json` ("The First Childhood", 12
vignettes, 96 seconds).
