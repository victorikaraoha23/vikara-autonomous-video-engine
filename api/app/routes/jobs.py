from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from api.app.core.config import get_settings
from api.app.dependencies.auth import require_api_key
from api.app.dependencies.db import get_job_repository
from api.app.schemas.jobs import (
    CreateJobRequest,
    CreateJobResponse,
    JobEventResponse,
    JobStatusResponse,
    RetryJobResponse,
)
from engine.database.models import Job
from engine.database.repositories import JobRepository
from engine.orchestration.state_machine import is_terminal, validate_transition
from engine.rendering.dispatcher import render_job
from engine.rendering.remotion_renderer import split_script

router = APIRouter(dependencies=[Depends(require_api_key)])

RENDER_STATUS_TO_PROGRESS = {"queued": 0, "rendering": 40, "completed": 100}


def _spawn_render(job_id: str) -> None:
    """Phase 1 keeps in-process background rendering; Phase 3 moves this to workers."""
    import threading

    threading.Thread(target=render_job, args=(job_id,), daemon=True).start()


def _status_response(job: Job) -> JobStatusResponse:
    data = JobStatusResponse(
        **job.to_dict(),
        video_url=f"/v1/jobs/{job.id}/video" if job.status == "completed" else None,
    )
    return data


@router.post("/jobs", status_code=202, response_model=CreateJobResponse)
def create_job(payload: CreateJobRequest, repo: JobRepository = Depends(get_job_repository)):
    if payload.idempotency_key:
        existing = repo.get_by_idempotency_key(payload.idempotency_key)
        if existing is not None:
            return CreateJobResponse(
                job_id=existing.id,
                status=existing.status,
                progress=existing.progress,
                status_url=f"/v1/jobs/{existing.id}",
                result_url=f"/v1/jobs/{existing.id}/result",
            )

    job_id = f"job_{uuid.uuid4().hex[:20]}"
    job = Job(
        id=job_id,
        idempotency_key=payload.idempotency_key,
        status="queued",
        stage="render",
        title=payload.title,
        request=payload.model_dump(),
        spec=payload.spec.model_dump() if payload.spec else None,
        scenes=split_script(payload.script) if payload.script else [],
    )
    repo.create(job)
    _spawn_render(job_id)
    return CreateJobResponse(
        job_id=job_id,
        status=job.status,
        progress=0,
        status_url=f"/v1/jobs/{job_id}",
        result_url=f"/v1/jobs/{job_id}/result",
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return _status_response(job)


@router.get("/jobs/{job_id}/events", response_model=list[JobEventResponse])
def get_job_events(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    if repo.get(job_id) is None:
        raise HTTPException(404, "Job not found")
    return [
        JobEventResponse(**event.to_dict()) for event in repo.get_events(job_id)
    ]


@router.post("/jobs/{job_id}/cancel", response_model=JobStatusResponse)
def cancel_job(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if is_terminal(job.status):
        raise HTTPException(409, f"Job is already {job.status}")
    validate_transition(job.status, "cancelled")
    updated = repo.transition(job_id, "cancelled", stage=job.stage)
    assert updated is not None
    return _status_response(updated)


@router.post("/jobs/{job_id}/retry", response_model=RetryJobResponse)
def retry_job(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "failed":
        raise HTTPException(409, f"Only failed jobs can be retried (status: {job.status})")
    validate_transition("failed", "queued")
    updated = repo.transition(job_id, "queued", stage="render", error=None)
    assert updated is not None
    _spawn_render(job_id)
    return RetryJobResponse(job_id=job_id, status="queued")


@router.get("/jobs/{job_id}/result")
def get_result(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "completed":
        raise HTTPException(409, f"Job is not completed (status: {job.status})")
    result = {
        "job_id": job.id,
        "status": job.status,
        "title": job.title,
        "video_url": f"/v1/jobs/{job.id}/video",
        "output_checksum": job.output_checksum,
        "renderer_version": job.renderer_version,
    }
    manifest_path = Path(job.output_file or "").parent / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        result["timeline"] = manifest.get("timeline")
        result["probed"] = manifest.get("probed")
    else:
        result["duration_estimate_seconds"] = round(len(job.scenes) * 6, 1)
    return result


@router.get("/jobs/{job_id}/video")
def get_video(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "completed":
        raise HTTPException(409, "Video is not ready")
    path = job.output_file
    if not path or not Path(path).exists():
        raise HTTPException(404, "Rendered file not found")
    return FileResponse(path, media_type="video/mp4", filename=f"{job_id}.mp4")
