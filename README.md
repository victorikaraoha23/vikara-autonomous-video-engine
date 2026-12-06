# Vikara Autonomous Video Engine

A local-first prototype that turns a plain-text script into an animated MP4.

## Prototype architecture

- **FastAPI**: job API and orchestration boundary.
- **Remotion**: deterministic animated composition.
- **Local filesystem**: prototype job/output storage.
- **n8n**: calls the API later; it does not render video.
- **Modal**: deployment target after local rendering is proven.

We intentionally do not vendor/fork Remotion, Blender, Three.js, Motion Canvas, or FFmpeg. They remain external tools/dependencies; combining their source trees creates licensing, update, build, and maintenance problems.

## Requirements

- Node.js 20+
- Python 3.11+
- npm

## Run locally (Windows)

### 1. Install Remotion

```powershell
cd remotion
npm install
```

### 2. Start the API in another terminal

```powershell
cd api
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Submit a script

```powershell
$body = @{
  title = "Vikara: From Idea to Motion"
  script = "Ideas become stories. Stories become motion. This is the first Vikara video."
} | ConvertTo-Json

Invoke-RestMethod -Uri http://localhost:8000/jobs -Method Post -ContentType "application/json" -Body $body
```

Poll the returned job ID at `GET /jobs/{job_id}`. When completed, open `GET /jobs/{job_id}/video`.

## v0 scope

- Plain script input.
- Deterministic sentence-to-scene splitting.
- Animated title/text scenes.
- Portrait 1080x1920 composition at 30fps.
- MP4 output.
- Job status and video retrieval.

## Deliberate exclusions

No database, object storage, AI model, voice generation, music generation, Blender, Three.js, Motion Canvas, Rive, or publishing integration yet. We add these after proving the first render path.

## API

- `GET /health`
- `POST /jobs` with `{ "script": "...", "title": "..." }`
- `GET /jobs/{job_id}`
- `GET /jobs/{job_id}/video`

## Important prototype limitations

The API starts a local Remotion render subprocess in a background thread and keeps job state in process memory plus local JSON files. This is suitable for local prototyping only. Before Modal deployment, move rendering to isolated workers, persist job state, upload outputs to object storage, secure the API, and add cancellation/timeouts and robust recovery.

Remotion has its own licensing terms. Verify the current licence and commercial eligibility before monetised/commercial use.
