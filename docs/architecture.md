# Architecture

Vikara Autonomous Video Engine — AI-directed video production with a deterministic rendering core.

The full build plan (10 phases) lives with the project owner. This document records the current
architecture and the decisions made so far.

## Guiding rule

AI decides *what* to create; the rendering engine reliably executes *how* to create it. Each
production stage gets explicit inputs, outputs, validation, and failure handling in its own phase.

## Phase 1 — Foundation (complete)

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

## Phase 2 — Rendering core (complete)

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

## Phase 3 — Job orchestration (complete)

Phase 3 replaces in-process background rendering with a database-backed worker pool. The
PostgreSQL job tables remain the single source of truth; Redis is only an optional wakeup
channel to reduce poll latency, and everything works (just with polling latency) when Redis
is unreachable or absent.

```
POST /v1/jobs
  ├─ inline mode (VIKARA_INLINE_WORKER=true, local dev): run_job_now() in a worker thread
  └─ compose/production: workers/general_worker.py polls (or wakes on Redis pub/sub)
       └─ Worker.run()
            ├─ recover_stale_jobs()       — heartbeats expired → requeue (bounded by attempts)
            ├─ claim_next_queued()        — atomic claim, respects next_attempt_at
            └─ process_job()
                 ├─ heartbeat thread      — refreshes heartbeat_at while rendering
                 ├─ DbCheckpoint          — should_cancel / completed_scene / record_scene
                 ├─ render_video_spec()   — per-scene checkpoints; JobCancelled aborts cleanly
                 └─ _handle_failure()     — bounded retry w/ backoff + jitter, else failed
```

Key decisions:

- **Database is the authority.** Claiming uses a conditional `UPDATE ... WHERE status='queued'
  AND (next_attempt_at IS NULL OR next_attempt_at <= now())` so two workers can never claim
  the same job. Heartbeats, cancellation flags, and scene checkpoints are all plain columns
  and tables — no Redis dependency for correctness.
- **Scene-level checkpoints.** `job_scenes` records each completed scene with a hash of its
  inputs (`engine/rendering/checkpoints.py`). On retry, completed scenes are reused and only
  the failed scene re-renders, so one broken scene no longer restarts the whole job. Stage
  progress is tracked in `job_stages` (migration `0003_orchestration`).
- **Bounded retries with backoff.** `engine/orchestration/retry.py` — attempts counted on the
  job row, exponential backoff (2 s × 2^n, 5 min cap) with jitter, `PermanentJobError` for
  validation failures skips retries entirely. `rendering → queued` was added to the state
  machine for worker retries.
- **Cooperative cancellation.** `POST /v1/jobs/{id}/cancel` sets `cancel_requested`; the
  pipeline checks it between scenes (and before normalisation/concat) and raises
  `JobCancelled`, which the worker maps to the `cancelled` terminal state.
- **Concurrency + recovery.** Each worker runs at most `VIKARA_WORKER_MAX_CONCURRENT` jobs;
  jobs whose heartbeat is older than `VIKARA_WORKER_HEARTBEAT_TTL_SECONDS` are requeued so a
  crashed worker's work is not lost.
- **Inline worker for local dev.** The API runs an inline worker thread by default
  (`VIKARA_INLINE_WORKER=true`) so a single `uvicorn` still works end-to-end; docker-compose
  disables it and runs the dedicated `workers/general_worker.py` container.

Verification (Phase 3): 71 tests passing — retry policy units, claim atomicity and
`next_attempt_at` gating, stale requeue vs. exhausted-budget failure, cancellation in queued
and rendering states, stage lifecycle, checkpoint reuse on retry, and real end-to-end worker
renders (Remotion typography → normalise → concat → manifest).

## Phase 4 — AI director (current)

Phase 4 lets a topic or a script become a validated production plan. The AI decides
*what* to create; the deterministic engine still executes *how*. No model output
reaches the renderer without passing strict Pydantic validation.

```
POST /v1/jobs {brief | script | spec}
  └─ worker (stage: direct)
       ├─ provider adapter (openai_compatible | anthropic)
       ├─ prompt contract (engine/director/prompts.py)  — exact JSON schema
       ├─ extract_json → validate_plan (ProductionPlan: brief + narration + VideoSpec)
       ├─ malformed? → one repair re-prompt with validation errors → else DirectorError
       ├─ validated spec persisted to job.spec (retry never re-bills the LLM)
       └─ stage: render (Phase 2 pipeline, unchanged)
```

Key decisions:

- **Provider adapters, no vendor lock-in.** `engine/director/providers.py` defines a
  minimal `TextProvider` interface with two adapters: `OpenAICompatibleProvider` (covers
  OpenAI, Mistral, OpenRouter, Groq, …) and `AnthropicProvider`. Each implements
  authentication, timeouts, bounded retries with backoff, rate-limit handling, and
  request/response metadata. 4xx rejections are permanent; 429/5xx/timeouts retry.
- **One JSON contract.** The director must return a single JSON object matching
  `ProductionPlan` (title, brief, audience, narration_script, and a full `VideoSpec`).
  Allowed scene types, enums, and numeric ranges in the prompt mirror the Pydantic
  schemas exactly; anything outside the contract is rejected.
- **Malformed output: correct or fail cleanly.** On validation failure the director
  re-prompts once (configurable via `VIKARA_DIRECTOR_REPAIR_ATTEMPTS`) with the readable
  validation errors. Failure after that raises `DirectorError` — a permanent job error,
  because retrying the same prompt cannot fix a schema violation. Provider outages, in
  contrast, remain retryable job failures.
- **Scripts are preserved.** `script` + `use_director: true` instructs the director to
  split the author's narration into scenes verbatim; without the flag, script jobs keep
  the deterministic splitter from Phase 1. Supplied `spec` jobs never touch the LLM.
- **Validated plans are checkpoints.** Once a plan validates, its spec is stored on the
  job row; retries re-render from the stored spec without calling the provider again.
  A `storyboard_validated` event records provider, model, scene count, and token usage.
- **Controlled revision planning.** `Director.plan_revision(previous_spec, findings)`
  produces a corrected plan from QA findings, constrained to change only what the
  findings require — the hook Phase 7 will drive automatically.

Configuration: `VIKARA_DIRECTOR_PROVIDER` (`none` disables AI storyboarding — brief
jobs then fail permanently with a clear message), `VIKARA_DIRECTOR_MODEL`,
`VIKARA_DIRECTOR_BASE_URL`, `VIKARA_DIRECTOR_API_KEY`, `VIKARA_DIRECTOR_TIMEOUT_SECONDS`,
`VIKARA_DIRECTOR_MAX_OUTPUT_TOKENS`, `VIKARA_DIRECTOR_REPAIR_ATTEMPTS`. The API key is
never logged, persisted, or returned by any endpoint.

Verification (Phase 4): 108 tests passing — adapter behaviour against mocked HTTP
(auth headers, 429 retry then success, 5xx exhaustion, 401 permanent, timeouts), JSON
extraction from fenced/prose-wrapped output, schema validation errors, repair flow with
validation errors fed back, permanent-vs-retryable classification, end-to-end directed
renders (brief → validated spec → real Remotion + Blender MP4), retry reusing the
persisted spec without a second provider call, and API brief-mode acceptance rules.
