# OpenMontage — Autonomous Video Engine

OpenMontage turns a creative brief or script into a finished, quality-checked video. AI handles creative planning; deterministic rendering produces predictable output. The engine exposes an asynchronous API for automation systems such as n8n. Social publishing remains outside the renderer.

## Production pipeline

1. **Direct** — an AI provider converts a brief or script into a validated storyboard and VideoSpec. A caller may submit a validated VideoSpec directly.
2. **Prepare** — resolve reusable visual assets, generate optional narration/music, and create captions.
3. **Render** — render typography with Remotion and 3D scenes with trusted Blender templates; FFmpeg normalises, assembles and packages the output.
4. **Validate** — technical QA blocks corrupt or nonconforming output. Optional AI creative review can request a bounded targeted revision.
5. **Deliver** — persist the result, expose authenticated/signed downloads, and optionally notify n8n through signed callbacks.

PostgreSQL is the production source of truth. Workers claim jobs with atomic conditional updates; Redis is intentionally not used. Database polling is simpler and sufficient until measured queue latency justifies a broker.

## Requirements

- Python 3.11+
- Node.js 22+
- FFmpeg and FFprobe
- Blender for jobs containing 3D scenes
- PostgreSQL for multi-worker deployment; SQLite is supported locally

## Local setup (PowerShell)

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt
    New-Item -ItemType Directory -Force data | Out-Null
    Copy-Item .env.example .env
    cd remotion
    npm ci
    cd ..
    alembic upgrade head
    uvicorn api.app.main:app --reload --port 8000

On macOS/Linux, activate with source .venv/bin/activate. Install FFmpeg separately. Install Blender when you intend to render 3D scenes.

The local API starts one managed inline worker when VIKARA_INLINE_WORKER=true. For AI-directed briefs and scripts, configure VIKARA_DIRECTOR_PROVIDER, VIKARA_DIRECTOR_MODEL, and VIKARA_DIRECTOR_API_KEY. OpenAI-compatible providers are supported. A caller can submit a complete VideoSpec without an AI provider.

New jobs default to portrait 1080×1920 at 30 fps and 30 seconds. Set width, height, fps, and target_seconds to produce other formats and durations.

Open http://localhost:8000/docs for the API contract.

## API

- POST /v1/jobs — submit exactly one brief, script, or validated spec; returns 202 and a job ID.
- GET /v1/jobs/{id} — job status and cancellation state.
- GET /v1/jobs/{id}/events and /stages — execution history.
- POST /v1/jobs/{id}/cancel — request cooperative cancellation.
- POST /v1/jobs/{id}/retry — retry a failed job with a fresh attempt budget.
- GET /v1/jobs/{id}/result — result metadata and QA summary.
- GET /v1/jobs/{id}/video — retrieve the final MP4.
- GET /v1/jobs/{id}/download-url — issue a short-lived signed video URL.
- GET /v1/jobs/{id}/captions/{srt|vtt} — retrieve generated captions.
- GET /v1/health and /v1/ready — liveness and database readiness.

Job-management endpoints and download-url require X-API-Key when VIKARA_API_KEY is configured. Result, video, and caption retrieval accept either the API key or a job-scoped signed token. The old /jobs and /health aliases remain for compatibility.

## n8n callbacks

Include callback_url in a job request. Configure:

- VIKARA_SIGNING_SECRET — random secret of at least 32 characters in production.
- VIKARA_PUBLIC_BASE_URL — public HTTPS origin of the engine.
- VIKARA_WEBHOOK_ALLOWED_HOSTS — exact callback hostnames, e.g. ["n8n.example.com"].

A non-empty exact-host allowlist is required in every environment. Production callback URLs must use HTTPS and match the allowlist. Private-network destinations are denied by default; only explicitly enable them for a trusted local n8n instance. Callbacks are HMAC-signed and retried independently. Completed-job callbacks receive absolute, short-lived signed result and video URLs generated fresh for each delivery attempt; those tokens are not stored in the callback queue. Failed/cancelled callbacks carry terminal status and error details.

## Docker Compose

Copy .env.example to .env. Set POSTGRES_PASSWORD to a random 32+ character hexadecimal value (for example, openssl rand -hex 32). Then run:

    docker compose up --build

Compose runs PostgreSQL, a one-shot Alembic migration service, a lean API container, and a separate rendering worker image containing Python, Node/Remotion, Blender, FFmpeg and headless-browser libraries. API and worker share the job volume. PostgreSQL is not published to the host. The API and worker run non-root with read-only root filesystems and dropped Linux capabilities.

For production, set VIKARA_ENVIRONMENT=production, a 32+ character API key and signing secret, VIKARA_PUBLIC_BASE_URL to HTTPS, a callback host allowlist, and VIKARA_INLINE_WORKER=false. Production configuration fails closed when these requirements are not met.

## Development and verification

    ruff check --select F401,F821,I001,UP017 api engine workers blender/scripts tests
    python -m pytest -ra
    cd remotion && npx tsc --noEmit && npx remotion compositions src/index.ts

Use alembic upgrade head for schema changes. Production processes never call create_all; Alembic is the schema authority.

## Scope boundaries and remaining infrastructure

OpenMontage produces and validates video artifacts and exposes a job API. n8n orchestrates workflows and Buffer (or another publisher) distributes approved outputs. Platform-specific publishing logic does not belong in the rendering engine.

The current filesystem artifact store is suitable for local/Compose execution only. Shared object storage and a Modal worker adapter are required before ephemeral multi-host cloud rendering. They are intentionally not disguised as completed features.

Review Remotion's current licence and commercial terms before monetised use.
