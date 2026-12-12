# Ink Motion subsystem

**Status:** Phase 1 foundation in progress  
**Style:** OpenMontage Ink Motion  
**Implementation:** TypeScript, pure geometry and deterministic gait functions

## Purpose

Ink Motion is OpenMontage's native 2D character drawing and movement subsystem. It adapts selected techniques from JDhruv14/line-art-animation while keeping execution inside the existing Remotion renderer.

This first milestone deliberately provides reusable geometry and a gait solver. It does not yet replace the existing `stickSkeleton` renderer or claim visual integration is complete.

## Coordinate conventions

The upstream kit uses a local figure coordinate space with the ground near y=120 and the character facing +x. The first Ink Motion gait presets retain this convention so that the mechanics can be evaluated against the upstream reference.

The existing OpenMontage stickman uses its own local coordinate system. An explicit adapter is required before the new gait solver is connected to production character rendering. Do not mix the coordinate systems implicitly.

## Modules

### `geometry.ts`

- `createLimbGeometry(joints, width, penWidth, samples, endGap)`: returns a paper-filled curved band and two separate open ink stroke paths.
- `solveTwoBoneJoint(root, target, upperLength, lowerLength, bend)`: stable two-bone inverse kinematics with bounded reach.
- `hang(origin, length, degrees)`: deterministic hanging-point geometry.
- `minJerk(progress)`: bounded minimum-jerk interpolation.
- `distance(a, b)`: Euclidean distance.

All functions are pure and independent of the browser DOM.

### `gait.ts`

- `createGaitSolver({ kind })`: creates walk, shuffle or run configuration.
- `pose(phase, movement)`: returns hip, both ankle/knee positions, foot pitch, stance flags, leading foot and body bob.
- `speed`: figure-local units per second for the configured gait.

The solver uses normalized cycle phase and has no internal clock or mutable accumulator. Movement is blended toward a standstill through the explicit `movement` parameter.

### `index.ts`

Public exports for the subsystem.

## Adaptation and licensing

Selected geometry and gait techniques are adapted from JDhruv14/line-art-animation, MIT licensed. Attribution and the required license text are recorded in the repository's `THIRD_PARTY_NOTICES.md`.

The upstream kit's browser animation loop, DOM mutation helpers, pointer-driven wind and example application are intentionally not imported. They conflict with deterministic frame rendering or are outside this subsystem's first milestone.

## Current limitations

- Not yet wired into `CharacterFigure` or `stickSkeleton`.
- No face, expression, hand pose or clothing renderer yet.
- No action-track/OMAS gait mapping yet.
- No prop interaction changes.
- No rendered benchmark has yet demonstrated improved visual quality.

## Acceptance criteria for this foundation

1. Geometry functions reject invalid inputs and never emit non-finite coordinates for valid inputs.
2. IK respects segment lengths for reachable targets and clamps unreachable targets.
3. Gait output is frame-pure and stable under shuffled evaluation.
4. Walk, shuffle and run presets produce finite, coherent foot and knee positions.
5. The next integration milestone includes a real Remotion render and contact-sheet review.
