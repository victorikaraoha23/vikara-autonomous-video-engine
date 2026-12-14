from __future__ import annotations

import asyncio
import hmac
import os
import re
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import FileResponse, JSONResponse

from .pipeline import render_job
from .schemas import JobAccepted, JobSpec, JobStatus
from .store import JobStore

DATA_DIR = Path(os.environ.get("OPENMONTAGE_DATA_DIR", "./var")).resolve()
store = JobStore(DATA_DIR / "jobs")
MAX_CONCURRENT_JOBS = max(1, min(int(os.environ.get("MAX_CONCURRENT_JOBS", "1")), 4))
job_semaphore = asyncio.Semaphore(MAX_CONCURRENT_JOBS)
app = FastAPI(title="OpenMontage Stickman Render API", version="1.0.0")


@app.middleware("http")
async def body_size_limit(request: Request, call_next):
    raw_length = request.headers.get("content-length")
    if raw_length and raw_length.isdigit() and int(raw_length) > 1_000_000:
        return JSONResponse({"detail": "request body too large"}, status_code=413)
    return await call_next(request)


def require_token(authorization: str | None) -> None:
    expected = os.environ.get("OPENMONTAGE_API_TOKEN", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="API token is not configured securely")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="bearer token required")
    supplied = authorization[7:].strip()
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="invalid bearer token")


def validate_job_id(job_id: str) -> None:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", job_id):
        raise HTTPException(status_code=404, detail="job not found")


async def execute_queued_job(spec: JobSpec) -> None:
    async with job_semaphore:
        await render_job(spec, store, DATA_DIR)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "openmontage-stickman"}


@app.post("/v1/jobs", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
async def create_job(spec: JobSpec, background_tasks: BackgroundTasks,
                    authorization: str | None = Header(default=None)):
    require_token(authorization)
    try:
        store.create(spec.job_id, spec.model_dump(mode="json"))
    except FileExistsError:
        raise HTTPException(status_code=409, detail="job_id already exists") from None
    background_tasks.add_task(execute_queued_job, spec)
    return JobAccepted(job_id=spec.job_id, status="queued", status_url=f"/v1/jobs/{spec.job_id}")


@app.get("/v1/jobs/{job_id}", response_model=JobStatus)
async def get_job(job_id: str, authorization: str | None = Header(default=None)):
    require_token(authorization)
    validate_job_id(job_id)
    record = store.get(job_id)
    if not record:
        raise HTTPException(status_code=404, detail="job not found")
    return JobStatus(**{key: record.get(key) for key in JobStatus.model_fields})


@app.get("/v1/jobs/{job_id}/artifact")
async def get_artifact(job_id: str, authorization: str | None = Header(default=None)):
    require_token(authorization)
    validate_job_id(job_id)
    record = store.get(job_id)
    if not record:
        raise HTTPException(status_code=404, detail="job not found")
    if record["status"] != "succeeded" or not record.get("artifact_key"):
        raise HTTPException(status_code=409, detail="artifact is not ready")
    artifact = (DATA_DIR / record["artifact_key"]).resolve()
    if DATA_DIR not in artifact.parents or not artifact.is_file():
        raise HTTPException(status_code=404, detail="artifact not found")
    return FileResponse(artifact, media_type="video/mp4", filename=f"{job_id}.mp4")
