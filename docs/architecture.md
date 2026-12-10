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
- `POST /v1/jobs` — create job (202, returns immediately); honours `idempotency_key`; optional `callback_url` (SSRF-validated) for signed terminal-state callbacks
- `GET /v1/jobs/{id}` — status and progress
- `GET /v1/jobs/{id}/events` — stage event history
- `POST /v1/jobs/{id}/cancel` — cancel a non-terminal job
- `POST /v1/jobs/{id}/retry` — requeue a failed job
- `GET /v1/jobs/{id}/result` — final output metadata
- `GET /v1/jobs/{id}/video` — download the MP4 (API key **or** signed token)
- `GET /v1/jobs/{id}/captions/{srt|vtt}` — captions (API key **or** signed token)
- `GET /v1/jobs/{id}/download-url` — issue a short-lived signed download URL

When `VIKARA_API_KEY` is set, all job-management endpoints require the `X-API-Key` header;
download endpoints accept the API key or a signed token. Legacy `/jobs` and `/health` paths
are preserved for the existing prototype client.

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

## Phase 4 — AI director (complete)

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

## Phase 5 — Asset production (complete)

Phase 5 gives the engine a reusable, provenance-tracked asset library. Every visual
building block a plan needs is resolved from the library or produced on demand, and
*validated* — nothing unverified reaches the renderer, and a missing asset is detected
before any render time is spent.

```
validated VideoSpec
  └─ worker (stage: assets)
       └─ plan_job_assets(spec)
            ├─ collect_requests — scan scenes → geometry/background/image requests
            ├─ dedupe by input_hash (identical needs across scenes share one asset)
            ├─ AssetLibrary.resolve — registry lookup → reuse | produce
            │    ├─ produce: trusted Blender template | ffmpeg gradients | image provider
            │    └─ validate_asset_file — size budget, magic bytes / ffprobe
            └─ assets/manifest.json (per-job provenance record)
```

Key decisions:

- **Three asset strategies.** `geometry` (.blend) is built by a *trusted* Blender script
  (`blender/scripts/build_asset.py`) parameterised by a Pydantic-validated key — never
  generated code. `background` (.png) is built procedurally with ffmpeg gradients.
  `image` (.png) is generated through an OpenAI-compatible images adapter
  (`VIKARA_IMAGEGEN_PROVIDER`); with `none` (default), image requests fail as permanent
  capability errors rather than silently degrading.
- **The registry is the dedupe boundary.** `assets` DB rows are keyed by `input_hash`
  (sha256 of canonical type+key JSON, order-insensitive), so retried jobs and later jobs
  reuse the same validated file instead of paying for generation twice. Reuse also
  unions `scene_ids`, keeping per-asset usage provenance accurate.
- **Validation gates the library.** Files must exist, fit `VIKARA_ASSETS_MAX_FILE_BYTES`,
  and match their declared type: `.blend` files by magic bytes, images by ffprobe
  (still-image codec, dimensions in range). A rejected asset never enters circulation;
  a library file that disappears is marked rejected and regenerated on demand.
- **Manifests carry provenance.** Each job writes `assets/manifest.json` with the
  blueprint shape — `asset_id`, `type`, `source`, `file`, `license`
  (`original_generated_asset`), `scene_ids`, `status` — and the job result endpoint
  exposes it. Every asset answers: where did this come from, who licensed it, where is
  it used, did it pass validation.
- **Assets resolve before rendering.** The worker plans and validates all assets in the
  `assets` stage before the `render` stage begins; transient production failures retry
  with bounded attempts, and permanent gaps (no image provider configured) fail the job
  immediately with a clear classification.

Configuration: `VIKARA_ASSETS_DIR` (persistent library location),
`VIKARA_ASSETS_MAX_FILE_BYTES`, `VIKARA_IMAGEGEN_PROVIDER` / `_MODEL` / `_BASE_URL` /
`_API_KEY` / `_TIMEOUT_SECONDS`. The image API key is never logged or returned.

Verification (Phase 5): 140 tests passing — registry CRUD and hash-lookup semantics,
input-hash stability and order-insensitivity, validation (missing/empty/oversized files,
blend magic bytes, unreadable/corrupt/valid images, unknown types), image adapter
behaviour against mocked HTTP (auth header, b64_json decode, 429 retry, 403 permanent,
timeout exhaustion, config errors), planner collection/deduplication, manifest
provenance, bounded retry on transient failure, cross-job library reuse, permanent
image-capability failure, regeneration after rejection, and real end-to-end production
of gradient PNGs and Blender geometry assets inside worker jobs.

## Phase 6 — Audio production (complete)

Phase 6 gives jobs a real audio pipeline: narration segmented onto the master
timeline, a procedural music bed ducked under speech, one mixed track muxed
into the final MP4, and synchronised SRT/WebVTT captions.

```
validated VideoSpec + narration script
  └─ worker (stage: audio)
       └─ plan_job_audio(spec, narration)
            ├─ allocate_segments — sentences → scenes, weighted by scene duration
            ├─ narration provider (openai_compatible /audio/speech) per segment
            │    └─ probe actual duration vs scene timing (duration_ratio recorded)
            ├─ procedural music bed (ffmpeg sine pad, original generated asset)
            ├─ mix — narration at timeline offsets, music sidechain-ducked, limiter
            ├─ captions.srt + captions.vtt from the same segment timing
            └─ audio/manifest.json (per-segment provider metadata + durations)
  └─ worker (stage: render) — final mux: video + final_mix.wav → final.mp4
```

Key decisions:

- **One narration source, deterministically segmented.** Directed jobs persist the
  approved `narration_script` on the job row; sentences are allocated to scenes
  proportionally to scene durations, so the same script and spec always produce the
  same segment plan (and the same caption timing).
- **Providers stay behind adapters.** `engine/audio/tts.py` speaks to any
  OpenAI-compatible `POST {base_url}/audio/speech` endpoint with bounded retries;
  4xx rejections are permanent (`NarrationCapabilityError`), 429/5xx/timeouts retry.
  With `VIKARA_NARRATION_PROVIDER=none` (default) narration segments are recorded as
  `skipped` in the audio manifest instead of silently pretending the video is silent
  by design — Phase 7 QA will surface the gap.
- **Audio is validated like every other asset.** Segment files, the music bed, and the
  final mix are all ffprobe-verified; durations and provider metadata (model, voice,
  content type) land in `audio/manifest.json`, and each segment records
  `duration_ratio` — actual narration length vs scene timing — for QA.
- **The music bed is licensed by construction.** It is a quiet procedural ambient pad
  generated with ffmpeg (original generated asset, no third-party samples), with
  fades and tremolo for a broadcast-safe bed, ducked under narration via sidechain
  compression and hard-limited to prevent clipping.
- **Mixing happens before rendering; muxing at packaging.** The `audio` stage runs
  after `assets` and produces `final_mix.wav`; the render pipeline muxes it into the
  final MP4 without re-encoding video and records `audio_muxed` + `has_audio` in the
  render manifest. Audio files persist in the job directory, so a retry after a render
  failure never re-bills the TTS provider.
- **Captions come from the same timing.** SRT and WebVTT are built from the narration
  segments (word-weighted chunks of ≤ 8 words), downloadable via
  `GET /v1/jobs/{id}/captions/srt|vtt` and linked from the job result. `include_music`
  and `include_captions` are per-request options (both default true).

Configuration: `VIKARA_NARRATION_PROVIDER` (`none` | `openai_compatible`),
`VIKARA_NARRATION_MODEL`, `VIKARA_NARRATION_BASE_URL`, `VIKARA_NARRATION_API_KEY`
(never logged or returned), `VIKARA_NARRATION_VOICE`, `VIKARA_NARRATION_SPEED`,
`VIKARA_NARRATION_TIMEOUT_SECONDS`, `VIKARA_MUSIC_VOLUME`. The legacy prototype
script job (`render_script_video`) does not run the audio stage.

Verification (Phase 6): 167 tests passing — TTS adapter behaviour against mocked HTTP
(auth header, endpoint contract, 429 retry, 403 permanent, timeout exhaustion, empty
payload retryable, config errors), narration segmentation and duration-weighted scene
allocation, SRT/VTT formatting and word-weighted caption timing, full audio production
(real ffmpeg mixes: narration + ducked music, music-only, no-audio), retry recovery of
transient TTS outages, permanent capability errors, per-request include flags, and
end-to-end worker jobs producing narrated, mixed, muxed MP4s with captions —
including `has_audio` verification of the final file.

## Phase 7 — Quality assurance and revision

Phase 7 adds two independent QA systems and the bounded revision loop: a video that
renders successfully still has to *pass*.

```
render (stage: render)
  └─ worker (stage: qa)
       ├─ technical QA (deterministic, always on)
       │    ├─ integrity, duration, resolution, fps, codec/container
       │    ├─ audio present when required + peak-level clipping check
       │    ├─ captions, asset files, scene order vs storyboard
       │    └─ black/frozen-frame detection (warnings, not failures)
       ├─ frame sampling → qa/sampled_frames/ (bounded, deterministic)
       ├─ creative QA (optional, provider-based): one JSON verdict
       │    └─ fail → findings → Director.plan_revision → bounded re-render loop
       ├─ qa/technical_report.json + qa/creative_report.json
       └─ qa_completed | qa_revision_planned | qa_failed events
```

Key decisions:

- **Technical QA blocks; warnings don't.** Hard failures (wrong duration beyond
  `VIKARA_QA_DURATION_TOLERANCE_SECONDS`, wrong resolution/fps, missing audio track,
  undecodable file, missing library assets, scene-order drift) raise a permanent job
  error — deterministic inputs produce deterministic output, so retrying cannot fix a
  real defect; the report is persisted for human review. Black-frame and frozen-frame
  detections are warnings because dark or static typography scenes legitimately
  trigger them.
- **Creative QA is advisory, bounded, and provider-backed.** Off by default
  (`VIKARA_QA_CREATIVE_REVIEW=false`); when enabled it reuses the director provider.
  The reviewer returns one structured verdict (`passed`, `summary`, `findings` with
  severity + actionable issue); unparseable verdicts are re-prompted once, then fail
  the job permanently rather than looping. A failing verdict with concrete findings
  triggers `Director.plan_revision` — the Phase 4 hook — producing a new validated
  plan; the loop is bounded by `VIKARA_QA_MAX_CREATIVE_REVISIONS` (default 1). If the
  budget is exhausted and the reviewer still disapproves, the job *completes* but is
  flagged `needs_human_review` in the event log and result — a good render is never
  discarded because a critic is hard to please, and compute is never spent endlessly.
- **Revision is cheap by construction.** Asset-library dedupe means a revised plan
  reuses unchanged assets; narration files persist in the job directory and are
  reused without re-billing the TTS provider; scene checkpoints re-render only the
  scenes whose input hash changed.
- **Artifacts first.** `qa/technical_report.json`, `qa/creative_report.json`, and
  sampled frames land in the job directory regardless of the verdict, and the job
  result exposes a `qa` summary. `qa_failed`, `qa_revision_planned`, and
  `qa_completed` events record the full audit trail.

Configuration: `VIKARA_QA_DURATION_TOLERANCE_SECONDS`,
`VIKARA_QA_MAX_CREATIVE_REVISIONS`, `VIKARA_QA_CREATIVE_REVIEW`,
`VIKARA_QA_MAX_SAMPLE_FRAMES`. The legacy prototype script job does not run QA.

Verification (Phase 7): 184 tests passing — every technical check against real ffmpeg
rendered clips (integrity, duration tolerance, resolution, audio expected/missing,
missing assets, black-frame warnings), creative review against a scripted provider
(passing/failing verdicts, fenced JSON, inconsistent verdicts, retry exhaustion),
and end-to-end worker runs: technical QA artifacts + sampled frames, a creative
failure triggering a validated targeted revision that actually re-renders the new
storyboard, and revision-budget exhaustion completing with `needs_human_review`.

## Phase 8 — n8n integration (current)

Phase 8 closes the loop with the orchestrating n8n workflow: signed callbacks on
every terminal job state, SSRF-guarded callback URLs, and authenticated video
retrieval via short-lived signed download URLs.

```
job reaches terminal state (completed | failed | cancelled)
  └─ worker: schedule_callback → validate URL (SSRF) → persist webhook_deliveries row
       └─ dispatcher (worker thread + API lifespan thread, independent of rendering)
            ├─ claim (pending → sending, atomic)
            ├─ POST signed body (X-Vikara-Signature: sha256=<hex hmac of JSON body>)
            ├─ 2xx → delivered
            └─ failure → attempts+1 → retry with backoff (min(60, 2^n) + jitter)
                 └─ budget exhausted → failed (visible in webhook_deliveries)

n8n download flow:
  GET /v1/jobs/{id}/download-url (API key) → {url, expires_at}
  GET {url} → video (signed token OR API key)
```

Key decisions:

- **Callbacks are decoupled from rendering.** The worker only *schedules* a
  delivery — a persisted row in `webhook_deliveries` — and returns to the job
  loop immediately. A separate dispatcher loop (thread in the worker process and
  in the API lifespan for inline mode) performs the HTTP sends. A slow or down
  n8n endpoint can never delay or fail a render.
- **Deliveries retry with bounded backoff.** `min(60, 2^attempts) + jitter`
  seconds between attempts, capped by `VIKARA_WEBHOOK_MAX_ATTEMPTS`. Claiming is
  atomic (`pending → sending`), so multiple dispatcher processes can run safely.
  Every delivery keeps its final status, attempt count, last status code, and
  last error — the audit trail n8n needs to reconcile missed callbacks. The
  callback body carries metadata only (job id, status, title, error, checksum,
  URLs) — never the MP4 payload; n8n pulls the video through the download URL.
- **Callback URLs are SSRF-validated at schedule time.** Only http(s) with a
  resolvable hostname is accepted; when `VIKARA_WEBHOOK_ALLOW_PRIVATE_NETWORKS=false`,
  hosts resolving to private/loopback/link-local/reserved/multicast ranges are
  rejected before persisting. The default `true` suits Docker Compose deployments
  where n8n lives on an internal hostname. Invalid URLs submitted with a job are
  rejected with 422 at job creation; the worker additionally skips (with a
  warning) any callback whose URL fails validation.
- **Signatures authenticate both directions.** Webhook bodies are signed with
  `X-Vikara-Signature: sha256=<hmac_sha256(body, VIKARA_SIGNING_SECRET)>` over the
  exact JSON bytes (sorted keys), so n8n verifies authenticity and integrity.
  Download tokens are `{expiry}.{hmac(job_id:expiry)}` — short-lived
  (`VIKARA_SIGNED_URL_TTL_SECONDS`, default 300), bound to one job, carrying no
  secrets or job state, verified with constant-time comparison. Download
  endpoints accept a valid token *or* the API key; when no API key is configured
  the engine stays open (local dev mode).
- **`GET /v1/jobs/{id}/download-url`** issues the signed URL for a completed job
  (409 if not completed, 400 if signing is unconfigured). n8n calls it with its
  API key, then fetches the returned URL without further credentials.

Configuration: `VIKARA_SIGNING_SECRET`, `VIKARA_SIGNED_URL_TTL_SECONDS`,
`VIKARA_WEBHOOK_MAX_ATTEMPTS`, `VIKARA_WEBHOOK_TIMEOUT_SECONDS`,
`VIKARA_WEBHOOK_POLL_INTERVAL_SECONDS`, `VIKARA_WEBHOOK_ALLOW_PRIVATE_NETWORKS`.

Verification (Phase 8): 223 tests passing — token round-trip/expiry/wrong-job/
tamper rejection, body-signature correctness, SSRF validation (schemes, missing
hosts, private ranges, unresolvable hosts), signed delivery through a mock
transport, dispatcher claim/retry/backoff/exhaustion against the real database,
worker-scheduled callbacks on terminal states, and the API flow: download-url
issuance, token-authenticated video fetch, 401s without credentials, and 422 on
unsafe callback URLs.
