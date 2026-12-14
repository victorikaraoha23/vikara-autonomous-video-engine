# Engine Cleanup: Dependency Audit

Date: 2026-12-12
Audited ref: `b230ffe` (main after PR #38)
Working branch: `rebuild/engine-cleanup-2026-12-12`

## Current architecture gap

The production worker is still the legacy creative-production pipeline. It imports and executes the Director, asset planner/image generation, generated audio pipeline, creative QA/revision, VideoSpec/timeline, and fixed scene-family renderer. The API still accepts brief, script or VideoSpec. The new project-package validator and runner protocol are not connected to the API, database or worker.

The engine therefore cannot yet accept and render an arbitrary agent-authored Remotion project archive.

## Target engine responsibilities

1. Authenticated project-package intake and immutable input storage.
2. Manifest/archive validation and asset integrity checks.
3. Durable job state, idempotency, claims, heartbeat, recovery, cancellation and bounded retry.
4. Isolated project execution through a provider adapter. Submitted source must never execute in FastAPI or the trusted worker process.
5. Pinned Remotion runtime with GSAP/SVG/Ink Motion support.
6. FFmpeg/FFprobe assembly and technical media validation.
7. Artifact storage, signed downloads and signed callbacks.
8. Operational logs and metrics.

n8n owns research, scripting, storyboarding, visual direction, asset creation, narration/music/SFX generation, creative review, revisions, human approval and publishing.

## Modules to retire after the new path is live

| Legacy module | Current dependencies | Target action |
|---|---|---|
| `engine/director/*` | worker, creative QA/revision, tests | Move creative prompts/providers/storyboard to n8n skills; remove runtime. |
| `engine/assets/planner.py`, `imagegen.py` | worker, asset library, tests | Remove generation/planning; retain package asset validation. |
| `engine/audio/tts.py`, `music.py`, `sfx.py`, `tones.py`, `production.py` | audio production, worker, tests/scripts | Remove generation; retain deterministic supplied-audio mix/sync/captions. |
| `engine/qa/creative.py` | worker, director revision, scripts, tests | Move creative decisions to n8n. Contact sheets may remain diagnostic artifacts. |
| `engine/creative/*` | asset planner, Blender renderer, export script, tests | Remove Python-side brand selection from runtime; keep only required static Remotion tokens. |
| `engine/animation/scene_spec.py`, `families.py`, `timeline.py`, `shot_execution.py` | API, worker, old renderer, QA, tests | Retire VideoSpec and fixed scene-family orchestration after project rendering works. Do not remove Remotion's Ink Motion/GSAP/SVG source. |

## Keep and refactor

- `engine/database/*`: preserve durable jobs/events; add project revision, archive digest, runtime profile and runner attempt metadata using additive migrations.
- `engine/orchestration/retry.py`, `state_machine.py`: preserve and adapt.
- `engine/orchestration/worker.py`: replace creative pipeline methods with a project-job supervisor; retain claims, heartbeat, recovery, cancellation and callbacks.
- `engine/projects/package.py`: harden duplicate paths, file/directory collisions, ZIP CRC and file-content validation.
- `engine/projects/runner.py`: retain provider-neutral contract and implement an actual isolated provider.
- `engine/rendering/ffmpeg.py`, `profiles.py`: retain deterministic media processing and server-owned profiles.
- `engine/qa/technical.py`: rewrite to inspect output files and manifest, not VideoSpec.
- `engine/audio/mix.py`, `sync.py`, `captions.py`: retain only supplied-audio operations.
- `engine/delivery/*`, `engine/observability/*`: retain and adapt to the new artifact contract.

## Blender dependency chain

Blender cannot safely be removed as a single file/dependency change. It is imported by `engine/rendering/pipeline.py`, `engine/rendering/remotion_renderer.py` (for environment construction), and `engine/assets/procedural.py`. Blender scene types also appear in `engine/rendering/checkpoints.py` and `engine/animation/scene_spec.py`. The worker Dockerfile installs Blender, copies the Blender scripts and sets Blender-specific environment variables; CI installs Blender and runs fallback tests.

Remove Blender in one coordinated change: extract renderer environment construction into a neutral module, replace the VideoSpec renderer/checkpoint path, remove procedural Blender asset generation, then update Docker, CI and tests.

## Other legacy surface

- `api/app/routes/capabilities.py` and `specifications.py` expose the old VideoSpec contract; retire with that contract.
- Legacy root-level `/jobs` endpoints in `api/app/main.py` duplicate versioned routes; remove after compatibility is no longer required.
- `engine/showcase`, `examples/` and `pilot-short-out/` are demo/pilot assets, not runtime responsibilities. Move fixtures to tests/docs; do not ship rendered MP4s in the runtime image.
- `scripts/render_showcase.py` depends on legacy Director/audio/creative-QA modules; replace with a project-package benchmark.
- Preserve existing database data and migrations during the transition. Do not drop old tables/columns in the first migration.

## Cleanup sequence

1. Harden package validation and add immutable project input storage.
2. Implement/test the isolated runner provider and fixed output collection.
3. Add project-package API intake and additive database migration.
4. Replace the worker's creative pipeline with project-job supervision while preserving reliability mechanics.
5. Implement supplied-audio assembly and output-based technical QA.
6. Run and inspect the Loop Lore overthinking benchmark.
7. Remove Director, generation, creative-QA, VideoSpec and Blender code with their env vars, dependencies, Docker layers, API routes and tests.
8. Remove demo MP4s and obsolete showcase code from the production repository/image.
9. Verify no LLM/provider/image-generation/TTS/creative-review dependencies remain in the engine and submitted code cannot run outside the isolated runner.

## Safety boundary

No legacy module is deleted in this audit slice. The current worker still imports and executes those modules, so deleting them now would break job processing. The next implementation slice must establish the runner-backed project-job path; then legacy modules can be removed in coherent, testable groups.
