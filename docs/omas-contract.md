# OpenMontage Animation Specification (OMAS)

## Phase 1 contract

The first OMAS contract is deliberately a thin, versioned contract layer over
the existing `VideoSpec` v1. It does not introduce a second scene schema or
force a migration of stored jobs. The existing strict Pydantic scene models
remain the source of truth for accepted payloads.

- Contract name: `OpenMontage Animation Specification`
- Contract version: `1`
- Wire format: `VideoSpec`
- Capability discovery: `GET /v1/capabilities`
- Preflight validation: `POST /v1/specifications/validate`
- Job submission: `POST /v1/jobs` with a complete `spec`

All three endpoints use the existing API-key authentication policy. In
production, configure the API key as required by the deployment settings.

## Orchestrator responsibilities

n8n owns topic research, factual verification, script and narration,
storyboard, scene selection, character intent, choreography, creative review,
and revision decisions. OpenMontage executes the submitted plan. The engine
may reject unsupported or invalid instructions; it must not silently replace
the creative intent with a different action or invent missing scenes.

The renderer receives validated structured data only. Arbitrary Python,
JavaScript, shell commands, JSX, CSS, or executable source code are not part
of this contract.

## Capability discovery

n8n should call `GET /v1/capabilities` before constructing a specification.
The response is generated from the Pydantic models used by the render path,
so supported scene types, action vocabularies, frame rates, and limits are
not maintained in a separate hand-written list.

Clients should treat unknown capability fields as ignorable and should not
assume that a capability is supported unless it appears in the response.

## Preflight validation

Submit the complete `VideoSpec` JSON to `POST /v1/specifications/validate`.
A valid response includes a normalized specification and a summary containing
scene count, total duration, dimensions, frame rate, and estimated frames.
Invalid payloads return HTTP 422 with Pydantic validation details. Validation
does not create a job or consume renderer capacity.

## Current limitations — intentionally explicit

Contract v1 describes existing renderer capabilities, not the final hybrid
choreography system.

- Character action tracks are supported as ordered, normalized scene-time cues
  (maximum 12 per character), with deterministic pose transitions.
- The first bounded prop interaction supports one phone per stickman: it rests
  on a fixed desk anchor, moves into the right hand during the grasp window,
  follows the hand while held, and returns to the desk during release.
- This is not a general physics system: no free-form object transforms,
  collisions, object-to-object transfer, or multi-hand constraints are exposed.
- Prop interaction is currently limited to a single stickman character scene;
- Camera movement and shot metadata are currently constrained by existing
  scene-family models and renderer behavior.
- Blender is an optional specialized renderer, not a default dependency for
  every scene.
- Completed artifacts currently use the existing job artifact storage and
  download URL behavior. Shared object storage is a separate infrastructure
  milestone.

Future incompatible changes require a new contract version and an explicit
migration. Additive optional fields may be added to v1 only when old stored
specifications continue to validate and render unchanged.

## Example validation request

```json
{
  "title": "The notification",
  "width": 1080,
  "height": 1920,
  "fps": 30,
  "scenes": [
    {
      "type": "character_scene",
      "scene_id": "scene_001",
      "duration_seconds": 4,
      "character": {
        "style": "stickman",
        "pose": "sitting",
        "action": "reaching"
      }
    }
  ]
}
```

The example demonstrates the current schema only. It does not imply that
reaching and grasping a particular phone are already linked interactions.


## Timed character action tracks

A character may declare an optional `action_track`. Each cue uses `at` as a
normalized position within the scene (0 = start, 1 = end), an existing
supported action, an optional pose override, and a bounded transition
duration. Cue positions must be strictly increasing. The renderer evaluates
the track from the current frame, blending skeletal poses over the declared
transition window; no wall-clock animation state is used.

Example:

```json
{
  "style": "stickman",
  "pose": "sitting",
  "action": "idle",
  "action_track": [
    {"at": 0.18, "action": "turning"},
    {"at": 0.36, "action": "reaching", "transition_seconds": 0.24},
    {"at": 0.62, "action": "thinking", "pose": "hunched"}
  ]
}
```
