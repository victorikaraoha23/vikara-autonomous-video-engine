# OpenMontage Stickman-Only Rebuild

Status: active cleanup plan
Product scope: one dedicated 2.5D Stickman rendering workflow
Working branch: `rebuild/stickman-only-cleanup`

## Product boundary

OpenMontage is a rendering service for one visual style: cinematic 2.5D Stickman videos. n8n owns research, story development, script, storyboard, narration generation, creative decisions, QA acceptance decisions, scheduling, and publishing. OpenMontage accepts a validated, versioned Stickman scene specification, renders it, performs deterministic technical validation, stores the final artifact in Cloudflare R2, and returns job status and artifact references to n8n.

The visual style is fixed for this rebuild:
- Flat 2D-looking stickman characters with consistent rigs and thick ink outlines.
- Procedurally constructed low-poly 3D environments, props, lighting, shadows, and cameras.
- 2D HUD, captions, rules, phone screens, and graphic overlays.
- Vertical 1080x1920, 30 FPS as the initial production target.
- No AI-generated image or video frames.

## Target runtime boundary

- n8n is the only intelligence/orchestration layer.
- Modal hosts the rendering job runtime and its bounded execution lifecycle.
- Blender renders 3D environments and camera passes.
- Remotion renders stickman characters, HUD, captions, and 2D compositing layers.
- FFmpeg assembles picture/audio, encodes the final MP4, and supports technical QA.
- Cloudflare R2 stores durable inputs/assets/outputs where needed.
- The renderer must not call model APIs, publish content, or connect directly to Neon/PostgreSQL.
- Do not add a database, Redis, browser dashboard, multi-style registry, arbitrary project-code execution, or general-purpose plugin system without a demonstrated requirement.

## Keep only when used by the Stickman path

- A small authenticated job API and job lifecycle suitable for n8n -> Modal.
- Versioned Pydantic job/scene schemas and strict input validation.
- Blender scene construction and render scripts.
- Remotion Stickman rig, animation, HUD, captions, and compositing components.
- FFmpeg assembly/encoding and independent FFprobe validation.
- R2 artifact storage adapter and signed artifact references.
- Structured logs, bounded retries/timeouts/cancellation, resource limits, and cost accounting.
- Focused unit, integration, and real-render regression tests.

## Remove

- AI director, model-provider adapters, prompts, storyboard generation, creative revision, and image-generation orchestration (these belong in n8n).
- Generic multi-style scene families and unrelated animation workflows.
- Arbitrary submitted Remotion project packages and project-code execution/sandbox architecture. n8n submits data-only Stickman specs; it does not upload executable projects.
- Database-backed orchestration and database migrations unless a concrete requirement proves they are necessary. The engine must not connect to Neon directly.
- Showcase/pilot output artifacts and unrelated sample plans once references are removed.
- Unused brand variants, assets, dependencies, endpoints, environment variables, docs, and tests.

## Safety rules

- Work only on this rebuild branch; never modify `main` directly.
- Do not merge automatically. User approval is required for every merge.
- Do not delete runtime modules until imports, tests, Docker, CI, and deployment references are accounted for.
- Each deletion slice must remove or update its tests and docs in the same change.
- Do not claim a test passes if the required system binary is unavailable.
- No Modal deployment until local rendering is proven end-to-end.

## Execution order

1. Audit imports, API routes, worker lifecycle, Remotion entry points, Blender scripts, dependencies, tests, Docker, CI, and environment variables.
2. Remove abandoned arbitrary-project execution and generated artifacts.
3. Define the minimal data-only Stickman job contract and a single rendering path.
4. Replace the legacy director/database worker path with n8n-submitted jobs and a small bounded job runtime.
5. Retain and refactor only the Stickman character, environment, camera, lighting, compositing, audio-input, and FFmpeg modules that pass the new contract.
6. Remove multi-style, AI, database, showcase, and unused asset-generation code after reference checks.
7. Build and test one short local pilot; inspect the actual video and sampled frames.
8. Add automated visual/technical checks and resource controls.
9. Deploy to Modal and connect R2/n8n only after local proof.

## Current cleanup status

- [x] Dedicated rebuild branch created from the preserved production baseline.
- [x] Repository inventory and runtime/import references inspected.
- [x] Abandoned arbitrary-project package/runner and their tests/design doc removed.
- [x] Generated pilot output files removed.
- [ ] Complete module-by-module dependency map.
- [ ] Replace legacy worker and director/database orchestration.
- [ ] Remove unused multi-style and AI modules.
- [ ] Establish minimal Stickman job API and renderer contract.
- [ ] Local pilot and real-render verification.

## Baseline test note

The full legacy test suite was attempted in a disposable Linux workspace. It is not a valid clean baseline in that environment: the installed `static-ffmpeg` executable returned `Exec format error`; several media tests therefore failed before exercising application logic. One worker cancellation test also failed because the worker entered legacy asset generation before reaching its render stage. CI on the repository's pinned Ubuntu/Python 3.11 environment remains the authoritative baseline until the runtime is replaced.
