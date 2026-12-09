# Architecture

Vikara Autonomous Video Engine — AI-directed video production with a deterministic rendering core.

The full build plan (10 phases) lives with the project owner. This document records the current
architecture and the decisions made so far.

## Guiding rule

AI decides *what* to create; the rendering engine reliably executes *how* to create it. Each
production stage gets explicit inputs, outputs, validation, and failure handling in its own phase.

## Phase 1 — Foundation (current)

The original prototype was a single FastAPI module that kept job state in process memory and
spawned Remotion renders in background threads. Phase 1 keeps its behaviour but replaces the
foundation:

| Concern | Prototype | Phase 1 |
| --- | --- | --- |
| Job state | `JOBS` dict in memory | PostgreSQL (SQLite fallback for local dev) |
| Status source of truth | JSON files on disk | `jobs` table + append-only `job_events` |
| API | `/jobs`, `/health` | Versioned `/v1/...` (legacy paths still served) |
| Configuration | Hard-coded paths | `engine/config.py` (`VIKARA_`-prefixed env vars) |
| Rendering | Thread inside API process | `engine/rendering/remotion_renderer.py` (still in-process; workers arrive in Phase 3) |
| Migrations | None | Alembic (`engine/database/migrations`) |
| Deployment | Manual | Docker Compose (api, worker, postgres, redis) |

## Layout

```
api/         FastAPI app: routes, schemas, dependencies, logging
engine/      Domain core: config, database, orchestration, rendering
workers/     Worker entrypoints (placeholder until Phase 3)
remotion/    React compositions (unchanged in Phase 1)
tests/       Unit + integration tests (SQLite-backed)
infrastructure/docker/  Container images
```

`engine` never imports from `api`; the API layer depends on `engine`, not the reverse.

## Job state machine (Phase 1 scope)

`queued -> rendering -> completed | failed`, plus `failed -> queued` (manual retry) and
`queued | rendering -> cancelled`. Transitions are validated in
`engine/orchestration/state_machine.py`; every transition appends a `job_events` row so job
history survives restarts.

## Job records

`jobs` stores: id, unique idempotency key, status/stage/progress, original request, scene list,
output path + SHA-256 checksum, renderer version, error, timestamps, attempt count. `job_events`
is append-only.

## API

- `GET /v1/health` — process health
- `GET /v1/ready` — dependency checks (database)
- `POST /v1/jobs` — create job (202, returns immediately); honours `idempotency_key`
- `GET /v1/jobs/{id}` — status and progress
- `GET /v1/jobs/{id}/events` — stage event history
- `POST /v1/jobs/{id}/cancel` — cancel a non-terminal job
- `POST /v1/jobs/{id}/retry` — requeue a failed job
- `GET /v1/jobs/{id}/result` — final output metadata
- `GET /v1/jobs/{id}/video` — download the MP4

When `VIKARA_API_KEY` is set, all `/v1/jobs` endpoints require the `X-API-Key` header. Legacy
`/jobs` and `/health` paths are preserved for the existing prototype client.

## Security posture (Phase 1)

- Optional API-key auth on mutating endpoints.
- Non-root container user, `no-new-privileges`, only the API port published on loopback.
- Postgres/Redis are not exposed outside the Compose network.
- `.env` is git-ignored; `.env.example` carries placeholder names only.
- PostgreSQL/Redis credentials come from the environment, never from the repo.

## Known limitations (accepted for Phase 1)

- Rendering still runs inside the API process in a background thread; Phase 3 moves it to
  Redis-backed workers with heartbeats, timeouts, and crash recovery.
- The worker container is an idle placeholder that keeps the Compose topology shaped for Phase 3.
- AI director, Blender, FFmpeg packaging, QA, and n8n callbacks arrive in Phases 2–8.

## Phase 1 verification

- `python -m pytest` — 28 tests (state machine, script splitting, repositories, API, auth).
- `alembic upgrade head` / `downgrade base` verified against a fresh database.
- Boot smoke test: `/v1/health`, `/v1/ready`, job creation, idempotency replay, structured logs.

## Phase 2 — Rendering core (current)

Phase 2 adds the deterministic rendering core that a validated scene plan flows through:

```
VideoSpec (Pydantic-validated)
  └─ engine/animation/timeline.py ── master timeline (frames per scene)
       ├─ remotion_typography scenes ── Remotion "SceneClip" composition
       ├─ blender_3d scenes ── trusted Blender template (blender/scripts/build_and_render.py)
       └─ engine/rendering/ffmpeg.py ── normalise → concat → thumbnail → ffprobe verification
            └─ final.mp4 + thumbnail.jpg + manifest.json
```

Key decisions:

- **Controlled scene specification.** `engine/animation/scene_spec.py` defines the only way to
  describe a video: scene types (`remotion_typography`, `blender_3d`), allowed geometries,
  camera moves, lighting presets, render engines, fps/resolution bounds. The AI director
  (Phase 4) will emit exactly this JSON; nothing else executes.
- **Trusted Blender template, no generated code.** Blender builds scenes from data via
  `blender/scripts/build_and_render.py` (Cycles CPU or Workbench, H.264 output). Blender path is
  configured with `VIKARA_BLENDER_PATH`; optional `VIKARA_RENDERER_LIB_PATH` supplies extra
  shared libraries and `VIKARA_FONTCONFIG_PATH` supplies fonts for headless Chromium on
  minimal hosts.
- **Per-scene clips, then deterministic assembly.** Each scene renders to its own MP4, is
  normalised to the target resolution/fps/pixel format, and clips are concatenated with the
  ffmpeg concat demuxer. A manifest (timeline, probed metadata, per-scene renderer, checksum)
  is written next to the final MP4.
- **Spec-mode jobs.** `POST /v1/jobs` accepts either `script` (legacy deterministic split) or a
  full `spec`; `engine/rendering/dispatcher.py` routes to the matching render path. Job results
  expose the timeline and probed metadata.

Verification (Phase 2): real mixed 2D/3D render test — Remotion typography + Blender Cycles +
Remotion typography assembled into a valid 3.0 s H.264 MP4 (verified with ffprobe and frame
inspection), plus ffmpeg wrapper tests on synthetic clips. These integration tests auto-skip
when Blender/Remotion/ffmpeg are not installed.
