# Vikara Autonomous Video Engine

An AI-directed video-production engine: a topic, script, or brief goes in; a finished,
quality-checked MP4 comes out. Built as a modular production system — AI plans and directs,
deterministic scene code renders, automated QA evaluates, orchestration manages retries.

See [docs/architecture.md](docs/architecture.md) for the current architecture and phase status.

## Status: Phase 3 — job orchestration

- **FastAPI** job API (`/v1/...`) with durable **PostgreSQL** job records and an append-only
  event history. SQLite fallback for local development.
- **Remotion** render path from the original prototype, now DB-backed with a validated job
  state machine, idempotency keys, cancel/retry endpoints, and checksummed outputs.
- **Mixed 2D/3D rendering core**: validated `VideoSpec` scene plans drive Remotion typography
  scenes, headless **Blender** 3D scenes (trusted templates, no generated code), and an
  **FFmpeg** packaging pipeline (normalise → concat → thumbnail, with ffprobe verification).
- **Docker Compose** environment (api, worker, postgres, redis) for the sandbox VM.
- Structured JSON logging, optional API-key auth, Alembic migrations.
- **DB-backed worker pool**: jobs are claimed atomically from PostgreSQL with heartbeats,
  stale-job recovery, per-scene and per-stage checkpoints (one failed scene no longer
  restarts the whole job), bounded retries with exponential backoff + jitter, cooperative
  cancellation, and concurrency limits. Redis is an optional wakeup channel only; the
  database stays the source of truth. A built-in inline worker keeps local dev one-command.

Next phases: AI director (Phase 4), asset production (Phase 5), audio production (Phase 6).

## Requirements

- Node.js 20+ (Remotion rendering)
- Python 3.11+
- Docker (for the Compose environment)

## Run locally

### 1. Install dependencies

```bash
cd remotion && npm install
cd ../api && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure the environment

```bash
cp .env.example .env
# edit .env — the SQLite defaults work with no changes
```

### 3. Start the API

```bash
uvicorn api.app.main:app --reload --port 8000
```

### 4. Submit a script

```bash
curl -s -X POST http://localhost:8000/v1/jobs \
  -H 'Content-Type: application/json' \
  -d '{"title": "Vikara: From Idea to Motion",
       "script": "Ideas become stories. Stories become motion. This is the first Vikara video."}'
```

Poll `GET /v1/jobs/{job_id}`, then download `GET /v1/jobs/{job_id}/video` when completed.

Other endpoints: `/v1/jobs/{id}/events`, `/v1/jobs/{id}/cancel`, `/v1/jobs/{id}/retry`,
`/v1/jobs/{id}/result`, `/v1/health`, `/v1/ready`. The legacy `/jobs` and `/health` paths from
the original prototype still work.

### Run with Docker Compose (PostgreSQL + Redis)

```bash
cp .env.example .env
# set POSTGRES_PASSWORD and VIKARA_DATABASE_URL in .env
docker compose up --build
```

## Development

```bash
python -m pytest            # unit + integration tests (SQLite, no external services)
alembic upgrade head        # apply migrations to a fresh database
```

## Limitations

Before production: object storage for artifacts, secured callbacks to n8n, AI-directed scene
planning (Phase 4), and full QA.

Remotion has its own licensing terms. Verify the current licence and commercial eligibility
before monetised/commercial use.
