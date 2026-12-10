# Scene families

A scene family is a validated, typed payload describing one scene's content.
Renderers never see arbitrary model output: every family is a strict Pydantic
model, unknown fields are rejected, and no colors, code, or CSS ever reach the
renderer. The `Scene` union in `engine/animation/scene_spec.py` is the single
gate between the director and the renderers.

## The families

Eight motion-graphics families (`engine/animation/families.py`), rendered by
the `FamilyScene` Remotion composition:

| Family | Purpose | Key fields |
| --- | --- | --- |
| `cinematic_hook` | Attention-grabbing opening | `headline`, optional `kicker`, `motif` (orbit / particles / light_rays) |
| `kinetic_type` | Emphasised key phrase | `phrase`, `emphasis` (words must appear in the phrase), `motif` |
| `concept_diagram` | How concepts relate | 2-8 `nodes` with roles, 1-10 `edges`, `layout` (horizontal_flow / radial / layered) |
| `process_flow` | Sequences and cycles | 2-6 unique `steps`, `loop: true` draws a feedback cycle |
| `comparison` | Two sides plus verdict | `left` / `right` panels (label + 1-3 points), optional `verdict` |
| `quote_insight` | Pull quote or insight panel | `quote`, optional `attribution`, `kind` |
| `atmospheric_metaphor` | Abstract visual symbolism | `label`, `motif` (waves / orbit / particles / light_rays / geometric) |
| `infographic` | Metrics and magnitudes | 1-4 `metrics` (label / value / detail), optional `headline` |

Legacy types still validate for stored specs and render unchanged:

- `remotion_typography` — animated title card (`SceneClip` composition)
- `blender_3d` — trusted Blender template with typed objects/camera/lighting

## Validation rules (highlights)

- Every scene: `scene_id` matching `scene_<id>`, `duration_seconds` 0-60,
  `transition_in` / `transition_out` from the brand transition vocabulary
  (cut, directional_wipe, mask_reveal, scale_blend, light_sweep).
- Spec level: unique scene ids, 1-60 scenes, total duration ≤ 600 s, even
  dimensions between 64 and 4096, fps in {24, 25, 30, 60}.
- Diagram graphs: unique node ids, no self or duplicate edges, every node
  reachable from the first edge's source.
- Process steps and comparison points must be non-blank and unique.
- Kinetic emphasis words must appear in the phrase; no blank text anywhere.

## Dispatch

`composition_for(scene)` maps `remotion_typography` → `SceneClip`, family
types → `FamilyScene`; `render_video_spec` renders `blender_3d` via the
trusted template. Adding a family means adding a model to `families.py`,
adding it to the `Scene` union, a `FamilyScene` branch, and tests — existing
stored specs keep validating unchanged.
