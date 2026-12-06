from __future__ import annotations

import json
import re
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
REMOTION_DIR = ROOT / "remotion"
JOBS_DIR = ROOT / "renders" / "jobs"
JOBS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Vikara Autonomous Video Engine", version="0.1.0")
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()


class CreateJob(BaseModel):
    script: str = Field(min_length=10, max_length=12000)
    title: str = Field(default="A short story", max_length=120)


def split_script(script: str) -> list[str]:
    """Temporary deterministic planner; AI scene planning comes later."""
    chunks = re.split(r"(?<=[.!?])\s+", script.strip())
    chunks = [chunk.strip() for chunk in chunks if chunk.strip()]
    return chunks[:12] or [script.strip()]


def update_job(job_id: str, **values) -> None:
    with LOCK:
        JOBS[job_id].update(values, updated_at=datetime.now(timezone.utc).isoformat())
        job_dir = JOBS_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / "job.json").write_text(
            json.dumps(JOBS[job_id], indent=2), encoding="utf-8"
        )


def render_job(job_id: str, title: str, scenes: list[str]) -> None:
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    props_path = job_dir / "input-props.json"
    output_path = job_dir / "video.mp4"
    props_path.write_text(
        json.dumps({"title": title, "scenes": scenes}), encoding="utf-8"
    )

    update_job(job_id, status="rendering", progress=10)
    command = [
        "npx", "remotion", "render", "src/index.ts", "ScriptVideo",
        str(output_path), "--props", str(props_path),
        "--codec", "h264", "--log", "error",
    ]
    try:
        result = subprocess.run(
            command, cwd=REMOTION_DIR, capture_output=True, text=True, timeout=1800
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout)[-5000:])
        update_job(
            job_id, status="completed", progress=100,
            output_file=str(output_path), error=None,
        )
    except Exception as exc:
        update_job(job_id, status="failed", progress=0, error=str(exc))


@app.get("/health")
def health():
    return {"status": "ok", "service": "vikara-video-engine", "version": "0.1.0"}


@app.post("/jobs", status_code=202)
def create_job(payload: CreateJob):
    job_id = str(uuid.uuid4())
    scenes = split_script(payload.script)
    now = datetime.now(timezone.utc).isoformat()
    job = {
        "job_id": job_id, "status": "queued", "progress": 0,
        "title": payload.title, "scenes": scenes,
        "created_at": now, "updated_at": now, "error": None,
        "output_file": None,
    }
    with LOCK:
        JOBS[job_id] = job
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "job.json").write_text(json.dumps(job, indent=2), encoding="utf-8")
    threading.Thread(
        target=render_job, args=(job_id, payload.title, scenes), daemon=True
    ).start()
    return {"job_id": job_id, "status": "queued", "status_url": f"/jobs/{job_id}"}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    with LOCK:
        job = JOBS.get(job_id)
    if not job:
        path = JOBS_DIR / job_id / "job.json"
        if not path.exists():
            raise HTTPException(404, "Job not found")
        job = json.loads(path.read_text(encoding="utf-8"))
    result = {key: value for key, value in job.items() if key != "output_file"}
    if job.get("status") == "completed":
        result["video_url"] = f"/jobs/{job_id}/video"
    return result


@app.get("/jobs/{job_id}/video")
def get_video(job_id: str):
    with LOCK:
        job = JOBS.get(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(409, "Video is not ready")
    path = Path(job["output_file"])
    if not path.exists():
        raise HTTPException(404, "Rendered file not found")
    return FileResponse(path, media_type="video/mp4", filename=f"{job_id}.mp4")
