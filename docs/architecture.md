# OpenMontage Architecture

## Product boundary

OpenMontage is an autonomous video-production engine, not a social scheduler. It accepts a brief, script, or validated production specification and returns a finished, technically validated video plus metadata. n8n owns workflow orchestration; Buffer owns social distribution.

## Single production path

Brief / Script -> AI Director -> Validated VideoSpec
Direct VideoSpec -----------------------> Validated VideoSpec
Validated VideoSpec -> Assets -> Audio/captions -> Scene rendering
Scene rendering -> Remotion motion-graphics families + Blender 3D
Render clips -> FFmpeg normalise / assemble / mux -> Technical QA (blocking)
Technical QA -> AI creative review + deterministic scorecard
QA rejection -> revision system (targeted scene repair, then bounded replan)
Accepted -> Final MP4 + manifests + metrics -> API download / signed callback -> n8n

There is one rendering path: every brief or script goes through the director; a caller with a complete VideoSpec can bypass the model. The old fixed-duration script composition and deterministic sentence splitter have been removed because they bypassed asset preparation, audio, scene checkpoints and QA.

## Runtime responsibilities

- api/ — FastAPI request validation, authentication, job status, metrics and artifact retrieval.
- engine/director/ — provider adapters, prompts, content understanding, storyboard parsing and Pydantic validation, plus the revision system (finding triage, targeted scene repair, audited attempts).
- engine/creative/ — the versioned brand system: Loop Lore tokens, Visual Bible, export to the Remotion renderer.
- engine/animation/ — typed scene families and specification, deterministic timeline.
- engine/assets/ — asset planning, generation adapters, validation, deduplication and provenance.
- engine/audio/ — optional narration, music, mixing and caption generation.
- engine/rendering/ — Remotion/Blender scene renderers with bundle reuse and render profiles, FFmpeg assembly, scene checkpoints.
- engine/qa/ — deterministic media checks, vision-frame creative review, deterministic scorecard, contact sheets.
- engine/observability/ — in-process stage/LLM/render/QA metrics, exposed at GET /v1/metrics and via structured logs.
- engine/orchestration/ — durable job claiming, worker lifecycle, retries, cancellation and recovery.
- engine/delivery/ — HMAC signing and independently retried callbacks.
- workers/ — dedicated worker process entrypoint.
- remotion/ and blender/ — trusted rendering templates. Model output is data, never executable code.

## Durable job model

PostgreSQL is the production source of truth. SQLite is for local development and tests. Workers poll the database; a conditional UPDATE ... RETURNING claims a queued job so two workers cannot both own the same record. Job state transitions and their audit events commit in one transaction. Heartbeats recover jobs abandoned by a crashed worker. Scene checkpoints allow retries to reuse completed scene renders. Retries are bounded; cancellation is cooperative and checked between expensive stages and scene renders.

Redis was removed. It was only a best-effort wakeup channel and had no subscriber; it added a service and dependency without improving dispatch. Database polling is simpler and sufficient until measured queue latency justifies a real broker.

Alembic is the only production schema authority. API and worker startup do not create tables. Compose runs a one-shot migration service before either process starts.

## Rendering contract

VideoSpec is the only render input. Pydantic validates dimensions, frame rate, scene types, duration, geometry, camera and render settings. Remotion renders typography scenes; Blender renders supported 3D scenes from trusted templates; FFmpeg normalises and concatenates clips, muxes audio, extracts a thumbnail and probes the final artifact. The engine writes a manifest and checksum beside each job output.

Generated assets are validated before reuse. The asset library deduplicates requests by stable input hash and records source/provenance. Narration and music are optional provider-backed stages; if no TTS provider is configured, the job records narration as skipped rather than pretending voiceover exists.

Technical QA is mandatory. AI creative review is optional and bounded; failed creative review can trigger only the configured number of targeted revisions. A job is never allowed to loop indefinitely.

## API and delivery

POST /v1/jobs accepts exactly one of brief, script, or spec and returns 202 with a job ID. Status, event history, stage history, cancellation, retry, result, video and caption endpoints are exposed under /v1. Idempotency keys are enforced by a unique database constraint; a concurrent retry returns the job created by the winning request.

When a callback is configured, the worker persists a delivery record and a separate dispatcher sends the HMAC-SHA256 signed payload. Delivery is at-least-once: consumers should deduplicate using job_id and terminal status. Claims are atomic; abandoned sending records consume retry budget and eventually fail rather than retrying forever. Completed-job callbacks include absolute, short-lived, job-scoped signed result and video URLs generated fresh for each delivery attempt. Signed URLs are not persisted in the callback queue. Failed/cancelled callbacks carry terminal status and error details.

## Security controls

- API key authentication is optional only in local/sandbox development. Production settings require a 32+ character API key and signing secret.
- Production requires a public HTTPS base URL, a separate worker process and private-network callback access disabled.
- Production callbacks require an exact hostname allowlist. Callback URLs are validated both when accepted and immediately before delivery; non-global resolved IPs are rejected unless private-network access was explicitly enabled for a trusted local environment.
- HTTP callbacks do not follow redirects and ignore environment proxy settings.
- Download tokens are HMAC-signed, scoped to one job and expire.
- API and worker run as non-root users. Compose drops Linux capabilities, enables no-new-privileges, keeps PostgreSQL private, and mounts only the shared artifact volume.
- Remotion and Blender consume validated structured data. The model cannot provide shell commands, JavaScript or Python to execute.

## Deployment boundary

Compose separates a small Python API image from a rendering image with Python, Node.js/Remotion, headless Chromium libraries, FFmpeg and Blender. The two services share the job volume. This is a complete single-host runtime, not a horizontally scalable artifact architecture.

Before Modal or multi-host workers, add a shared object-storage adapter for videos, thumbnails, manifests, audio and scene checkpoints. Local filesystem paths must not be treated as portable between ephemeral workers. The Modal adapter should implement the same worker/render contract without moving publishing logic into OpenMontage.

## Local development

1. Install Python dependencies with pip install -r requirements-dev.txt.
2. Install Node dependencies with cd remotion && npm ci.
3. Install FFmpeg; install Blender when testing 3D scenes.
4. Create the local data directory and .env.
5. Apply schema with alembic upgrade head.
6. Start uvicorn api.app.main:app --reload --port 8000 with VIKARA_INLINE_WORKER=true.
7. Configure a director provider for brief/script jobs, or submit a validated VideoSpec directly.

Tests use SQLite and Base.metadata.create_all() in fixtures only. Production startup always expects Alembic migrations to have been applied.
