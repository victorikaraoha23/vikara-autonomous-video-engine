# Vikara Autonomous Video Engine

An AI-directed video-production engine: a topic, script, or brief goes in; a finished,
quality-checked MP4 comes out. Built as a modular production system — AI plans and directs,
deterministic scene code renders, automated QA evaluates, orchestration manages retries.

See [docs/architecture.md](docs/architecture.md) for the current architecture and phase status.

## Status: Phase 8 — n8n integration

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
- **AI director**: submit a topic/brief (or a script with `use_director`) and a configured
  model provider returns a structured storyboard — brief, narration, and a validated
  `VideoSpec`. Output passes strict Pydantic validation, gets one repair re-prompt on
  malformed JSON, and is persisted as a checkpoint so retries never re-bill the LLM.
  Provider adapters cover any OpenAI-compatible API plus Anthropic; no vendor SDK needed.
- **Asset production**: every plan's visual needs are resolved from a reusable asset
  library before rendering starts. Assets are produced by trusted Blender templates,
  procedural ffmpeg gradients, or an optional image-generation adapter, then validated
  (size budget, magic bytes / ffprobe) before entering the library. Deduplication by
  content-hash of the asset key means retries and later jobs never pay twice, and each
  job records full provenance (source, license, scenes used, validation status) in an
  `assets/manifest.json`.
- **Audio production**: the approved narration script is segmented onto the master
  timeline and voiced through an optional OpenAI-compatible TTS adapter, mixed with a
  procedural music bed (ducked under speech, limiter-guarded), and muxed into the final
  MP4. Synchronised SRT/WebVTT captions are generated from the same timing, and every
  segment's provider metadata and actual-vs-planned duration is recorded in an
  `audio/manifest.json`.
- **QA and revision**: every job passes deterministic technical QA (integrity,
  duration, resolution, fps, encoding, audio presence and clipping, captions, asset
  files, scene order, black/frozen-frame detection) before it can complete, with
  reports and sampled frames persisted per job. Optional AI creative review reuses the
  director provider to return a structured verdict; concrete findings feed a bounded
  targeted-revision loop (validated re-plan → re-render only what changed). Jobs the
  system cannot confidently approve are flagged for human review, never looped forever.
- **n8n integration**: every terminal job state fires a signed webhook callback
  (HMAC-SHA256 over the body, `X-Vikara-Signature`) that n8n can authenticate.
  Callbacks are persisted and delivered by an independent dispatcher with bounded
  retries and exponential backoff — a slow n8n endpoint never delays a render.
  Callback URLs are SSRF-validated before use, and the completed video is fetched
  through a short-lived signed download URL (or the API key), never pushed as a
  payload.

Next phases: Modal deployment (Phase 9), hardening (Phase 10).

## Requirements

- Node.js 20+ (Remotion rendering)
- Python 3.11+
- Docker (for the Compose environment)

## Run locally

The local path uses SQLite and the inline worker. PostgreSQL and Redis are only needed for
the Docker Compose environment. Blender is optional unless a job contains `blender_3d` scenes.

### 1. Install dependencies (PowerShell)

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r api/requirements.txt
cd remotion
npm ci
cd ..
```

On macOS/Linux, activate with `source .venv/bin/activate` instead.

### 2. Configure local environment

```powershell
Copy-Item .env.example .env
```

Edit `.env` for local development and set:

```dotenv
VIKARA_DATABASE_URL=sqlite:///./video_engine.db
VIKARA_DATA_DIR=./data
VIKARA_RENDERS_DIR=./data/jobs
VIKARA_REDIS_URL=
VIKARA_INLINE_WORKER=true
```

Keep `VIKARA_API_KEY` empty for local testing, or set a key and send it in the `X-API-Key`
header. Do not commit `.env`.

### 3. Start the API

From the repository root with the virtual environment active:

```powershell
uvicorn api.app.main:app --reload --port 8000
```

Open `http://localhost:8000/docs` for the API schema.

### 4. Submit a script

```powershell
$body = @{ title = 'LoopLore: Why We Overthink'; script = 'Your brain is designed to detect threats. Sometimes it treats uncertainty like danger.' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/v1/jobs -ContentType 'application/json' -Body $body
```

Poll `GET /v1/jobs/{job_id}`, then download `GET /v1/jobs/{job_id}/video` when completed.
Other endpoints: `/v1/jobs/{id}/events`, `/v1/jobs/{id}/stages`, `/v1/jobs/{id}/cancel`,
`/v1/jobs/{id}/retry`, `/v1/jobs/{id}/result`, `/v1/jobs/{id}/download-url`, `/v1/health`,
and `/v1/ready`. The legacy `/jobs` and `/health` paths from the original prototype still
work. Add `callback_url` to the job payload to receive a signed webhook when the job
finishes; set `VIKARA_SIGNING_SECRET` to enable signatures and signed download URLs.

### Run with Docker Compose (PostgreSQL + Redis)

Copy `.env.example` to `.env`, set a strong `POSTGRES_PASSWORD`, and make the password in
`VIKARA_DATABASE_URL` match it. Then run:

```powershell
docker compose up --build
```

The API is published on `127.0.0.1:8000`; PostgreSQL and Redis remain internal to the Compose
network.

## Development

```bash
python -m pytest            # unit + integration tests (SQLite, no external services)
alembic upgrade head        # apply migrations to a fresh database
```

## Limitations

Before production: object storage for artifacts (renders live on the local disk of
the api/worker containers), AI-generated *visual* assets beyond simple imagery (image
generation requires configuring an OpenAI-compatible images provider; procedural
geometry/gradients are always available), AI-generated video footage, and multimodal
(image-based) creative review — the current creative QA reviews the production plan
and narration as text. Narration requires configuring an OpenAI-compatible TTS
provider; without one, narration segments are recorded as skipped in the audio
manifest and videos ship with the procedural music bed only. Webhook callbacks and
signed download URLs require setting `VIKARA_SIGNING_SECRET`; without it, callbacks
are delivered unsigned and the download-url endpoint returns 400.

Remotion has its own licensing terms. Verify the current licence and commercial eligibility
before monetised/commercial use.
