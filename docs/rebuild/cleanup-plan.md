# OpenMontage Rebuild Cleanup Plan

Baseline: `archive/pre-rebuild-main-2026-12-12`
Working branch: `rebuild/phase-1-cleanup`

## Safety rules

- Production `main` is not modified by this work.
- The archived baseline remains unchanged.
- PR #37 remains untouched.
- No bulk deletion or directory moves until import, runtime, Docker, CI, migration, and test references have been traced.
- Existing job data and migrations must remain readable during the transition.
- Every cleanup slice must have focused tests and a reviewable diff.
- No merge to `main` without explicit user approval.

## Target responsibility boundary

n8n owns research, scripting, storyboard, visual direction, character/prop design, choreography, source generation, audio generation, creative review, revisions, human approval, and publishing.

OpenMontage owns package intake, schema and asset validation, durable job lifecycle, isolated project execution, Remotion rendering, FFmpeg assembly, technical QA, artifact storage, and signed delivery.

## Keep

- PostgreSQL job persistence and repositories.
- Atomic claims, heartbeats, stale-job recovery, idempotency, cancellation, event history, and bounded retries.
- FastAPI authentication, health, metrics, and download signing.
- Remotion, GSAP, SVG, and Ink Motion foundations.
- FFmpeg/FFprobe processing and technical media validation.
- Durable webhook delivery, after its payload is adapted for the new artifact contract.

## Refactor

- Job request schemas and routes: add versioned project-package intake.
- Worker: retain reliability mechanics while replacing creative pipeline orchestration.
- Renderer: add an isolated submitted-project runner; do not execute submitted code in the API process.
- Checkpoints: include project revision, render unit, runtime profile, and renderer version.
- Audio/mix pipeline: accept supplied audio and timing.
- Asset validation: validate package-contained assets without creative asset generation.
- Database: add project/package/revision metadata without destructive migration of existing jobs.
- Artifact storage and result endpoints: support durable video, thumbnail, captions, manifest, QA report, and contact sheet.

## Move to n8n

- AI Director and creative prompts/providers.
- Storyboard generation and creative revision decisions.
- Asset planning and image generation.
- Narration, music, and SFX generation.
- Creative QA and Loop Lore visual direction/brand rules.

These modules are not to be deleted until the replacement workflow is proven and all references are accounted for.

## Retire from the active path after dependency verification

- Blender renderer and Blender-specific execution dependencies.
- VideoSpec-only scene-family pipeline.
- Old AI Director runtime dependencies.
- Creative asset-generation orchestration.
- Obsolete capability/specification endpoints.

Keep legacy source available until the new project runner passes the benchmark and the compatibility/migration plan is verified.

## Execution order

1. Complete reference audit across imports, tests, CI, Docker, environment variables, migrations, and runtime paths.
2. Add project package schema and validation tests without changing the existing job path.
3. Add project intake and immutable package storage.
4. Add isolated project runner with strict resource and network boundaries.
5. Add media assembly, technical QA, and artifact contract.
6. Adapt worker reliability, callbacks, cancellation, and recovery.
7. Run the Loop Lore overthinking benchmark and inspect rendered frames/video.
8. Remove legacy creative/Blender paths only after parity and migration checks.
9. Open a draft PR for review. Never merge automatically.

## Current status

- [x] Rebuild branch created from archived baseline.
- [x] Cleanup plan recorded.
- [ ] Full dependency and deployment reference audit.
- [x] Initial project manifest schema and ZIP validation added (CI verification pending).
- [ ] Project intake.
- [ ] Isolated runner.
- [ ] Media pipeline and artifact contract.
- [ ] Benchmark.
- [ ] Legacy retirement.

No production source code has been deleted or changed in this initial cleanup slice.
