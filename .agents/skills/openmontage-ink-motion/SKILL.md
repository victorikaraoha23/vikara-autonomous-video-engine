---
name: openmontage-ink-motion
description: Implement and review OpenMontage's deterministic Ink Motion character drawing and animation subsystem. Use for SVG line-art characters, articulated limbs, gait, foot planting, body mechanics, poses, and frame-pure motion in the OpenMontage Remotion project.
---

# OpenMontage Ink Motion

Read `docs/animation-platform-architecture.md` and `docs/ink-motion.md` before changing this subsystem.

## Architecture boundaries

- Remotion owns composition and frame rendering.
- SVG is the vector drawing substrate.
- Ink Motion owns character geometry and motion solvers.
- GSAP is reserved for coordinated multi-element choreography; use frame-pure functions for character geometry and continuous motion.
- Do not introduce a new renderer, animation framework, DOM animation loop, browser clock, or mutable frame-to-frame state.
- Do not execute model-generated JavaScript or JSX from OMAS.

## Determinism requirements

- Every pose or geometry result must be a pure function of explicit inputs.
- Never use Math.random(), Date.now(), performance.now(), requestAnimationFrame(), or a mutable simulation accumulator in render-time code.
- A frame must render identically when requested in ascending, descending, or shuffled order.
- Use seeded variation only when a stable seed is part of the input.
- Clamp invalid geometric targets and reject invalid configuration rather than emitting NaN or Infinity.

## Character drawing rules

- Preserve stable character proportions and silhouette across shots.
- Prefer curved, open double-stroke limbs over ruler-straight single lines or closed generic tubes.
- Keep pen width, limb width and local character scale proportional.
- Separate geometry calculation from React/SVG element rendering.
- Do not allocate or mutate DOM nodes during frame evaluation.
- Maintain the Loop Lore ink-on-charcoal visual identity and use semantic brand tokens for palette.

## Gait and acting rules

- A planted foot must remain spatially stable while the body advances.
- Do not use simple sine-wave bobbing as a substitute for gait mechanics.
- Model stance, swing, heel-off, foot pitch and body weight coherently.
- Character acting must eventually combine posture, head, face, hands and timing; changing only the eyes is not sufficient.
- Keep locomotion solvers separate from scene-specific choreography.

## Verification

- Add unit tests for edge cases, finite geometry, reach limits and deterministic frame evaluation.
- Add shuffled-frame evaluation tests.
- Render real benchmark clips for material visual changes.
- Inspect contact sheets and zoomed frame strips, especially feet, joints, silhouettes and object contact.
- Passing unit tests does not establish visual quality.
