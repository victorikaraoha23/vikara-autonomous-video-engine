# Stickman Rebuild — Initial Dependency Audit

## Confirmed current legacy dependencies

- `workers/general_worker.py` starts the legacy `engine.orchestration.worker.Worker` and initializes the SQLAlchemy database.
- `engine/orchestration/worker.py` imports the AI director, provider adapters, storyboard validation, revision logic, database repositories, asset planner, audio production, rendering, and QA. This is the primary dependency knot that prevents safe bulk deletion today.
- FastAPI routes depend on SQLAlchemy job and asset repositories. The current API is therefore not yet a minimal n8n-to-Modal render API.
- `engine/assets/library.py` imports image-generation providers and database asset persistence; `engine/assets/planner.py` imports the Loop Lore brand system.
- `engine/rendering/blender_renderer.py` imports the brand system. The Blender renderer is not yet isolated from the old creative/brand contract.
- Remotion contains useful Stickman-specific foundations (`components/characters.tsx`, `components/ink-motion/*`, `FamilyScene.tsx`, `DocumentaryScene.tsx`, `InkLocomotionBenchmark.tsx`) alongside generic diagrams, infographics, typography, and other scene-family components. These must be traced before removal.
- Blender has two scripts: `build_and_render.py` and `build_asset.py`. Their contracts must be inspected before deciding which one becomes the canonical environment renderer.

## Confirmed obsolete execution architecture

The `engine/projects` package implemented ZIP intake for arbitrary Remotion/TypeScript projects and a generic project runner protocol. It is incompatible with the new data-only Stickman job contract and was not imported by the active API/worker runtime. Its two unit tests and runner-isolation design document were removed in this cleanup slice.

## Confirmed obsolete generated artifacts

`pilot-short-out/` contained generated MP4, thumbnail, manifest, and caption files. They are not source code or required runtime assets and were removed from the active branch.

## Test environment finding

A full pytest run was attempted after installing Python requirements in the disposable workspace. The `static-ffmpeg` binary supplied by the package failed with `OSError: [Errno 8] Exec format error`, causing a large cluster of media-related failures. A worker cancellation test also exposed the legacy worker's dependency on asset production before render. These failures are recorded, not treated as regressions from this deletion slice. Run repository CI on Ubuntu 24.04/Python 3.11 with system FFmpeg and Blender for the authoritative baseline.

## Next dependency knot to replace

Replace the current `engine/orchestration/worker.py` path with a small Stickman job lifecycle that accepts a validated data-only scene spec from n8n and invokes one deterministic rendering pipeline. Only after that replacement has tests should the director, database, image-generation, generic asset planner, and legacy scene-family modules be deleted.
