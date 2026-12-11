# Scene families

A scene family is a validated, typed payload describing one scene's content.
Renderers never see arbitrary model output: every family is a strict Pydantic
model, unknown fields are rejected, and no colors, code, or CSS ever reach the
renderer. The `Scene` union in `engine/animation/scene_spec.py` is the single
gate between the director and the renderers.

## The families

Ten motion-graphics families (`engine/animation/families.py`), rendered by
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
| `character_scene` | Character-driven storytelling | `character` (archetype figure / shadow / outline, pose standing / sitting / hunched, action idle / walking / hesitating / reaching / turning, accent_role), optional `environment`, optional `prop` (door / clock / mirror), optional `label` |
| `environment_scene` | Environmental storytelling | `environment` (kind room / corridor / maze / abstract / memory, motion static / receding / expanding / looping, intensity 0-1), optional `label` |

### Character continuity

The archetype is the character's identity: the same archetype renders the same
person across scenes — identical proportions, silhouette and color treatment.
`figure` is the protagonist, `shadow` is the anxious or avoided self, and
`outline` is memory or absence. When the director wants a recurring character,
it reuses the same archetype instead of switching it scene to scene.

### Directed camera

When a scene carries a `ShotPlan` (`scene.shot`), the `DirectedCamera`
component (`remotion/src/components/camera.tsx`) maps
`scene.shot.camera_movement` (push_in, pull_back, pan_left, pan_right,
tilt_up, tilt_down, drift, static) to frame-pure transforms on the subject,
while the existing ambient `CameraMove` keeps operating on the background —
subject and environment move independently. All transforms are pure functions
of the frame, so renders are reproducible in any frame order.

Legacy types still validate for stored specs and render unchanged:

- `remotion_typography` — animated title card (`SceneClip` composition)
- `blender_3d` — trusted Blender template with typed objects/camera/lighting;
  may declare a 2D alternative via `fallback_scene` / `fallback_family`, which
  the pipeline renders when the 3D render fails (and requires before starting
  when Blender is unavailable)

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
