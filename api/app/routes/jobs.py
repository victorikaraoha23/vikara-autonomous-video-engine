from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from api.app.core.config import get_settings
from api.app.dependencies.auth import require_api_key, verify_download_access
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
from engine.delivery.signing import create_download_token
from engine.delivery.webhooks import validate_callback_url
from engine.orchestration import queue
from engine.orchestration.state_machine import is_terminal, validate_transition
from engine.rendering.remotion_renderer import split_script

router = APIRouter()


def _spawn_render(job_id: str) -> None:
    """Dev mode: run an inline worker thread. In deployment the worker service polls the database."""
    settings = get_settings()
    if settings.inline_worker:
        from engine.orchestration.worker import run_job_now

        threading.Thread(target=run_job_now, args=(job_id,), daemon=True).start()
    else:
        queue.notify_job_ready()


def _status_response(job: Job) -> JobStatusResponse:
    return JobStatusResponse(
        **job.to_dict(),
        video_url=f"/v1/jobs/{job.id}/video" if job.status == "completed" else None,
    )


@router.post("/jobs", status_code=202, response_model=CreateJobResponse)
def create_job(
    payload: CreateJobRequest,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    if payload.callback_url is not None:
        settings = get_settings()
        try:
            validate_callback_url(
                payload.callback_url,
                allow_private_networks=settings.webhook_allow_private_networks,
            )
        except ValueError as exc:
            raise HTTPException(422, f"Invalid callback_url: {exc}") from exc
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
    directed = payload.brief is not None or payload.use_director
    job = Job(
        id=job_id,
        idempotency_key=payload.idempotency_key,
        status="queued",
        stage="direct" if directed else "render",
        title=payload.title,
        request=payload.model_dump(),
        spec=payload.spec.model_dump() if payload.spec else None,
        scenes=[] if directed else (split_script(payload.script) if payload.script else []),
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
def get_job(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return _status_response(job)


@router.get("/jobs/{job_id}/events", response_model=list[JobEventResponse])
def get_job_events(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    if repo.get(job_id) is None:
        raise HTTPException(404, "Job not found")
    return [JobEventResponse(**event.to_dict()) for event in repo.get_events(job_id)]


@router.get("/jobs/{job_id}/stages")
def get_job_stages(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    from engine.database.repositories import JobStageRepository

    if repo.get(job_id) is None:
        raise HTTPException(404, "Job not found")
    return [stage.to_dict() for stage in JobStageRepository().get_stages(job_id)]


@router.post("/jobs/{job_id}/cancel", response_model=JobStatusResponse)
def cancel_job(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if is_terminal(job.status):
        raise HTTPException(409, f"Job is already {job.status}")
    if not repo.request_cancel(job_id):
        raise HTTPException(409, "Job cannot be cancelled")
    updated = repo.get(job_id)
    assert updated is not None
    return _status_response(updated)


@router.post("/jobs/{job_id}/retry", response_model=RetryJobResponse)
def retry_job(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "failed":
        raise HTTPException(409, f"Only failed jobs can be retried (status: {job.status})")
    validate_transition("failed", "queued")
    updated = repo.transition(
        job_id, "queued", stage="render", error=None, next_attempt_at=None
    )
    assert updated is not None
    _spawn_render(job_id)
    return RetryJobResponse(job_id=job_id, status="queued")


@router.get("/jobs/{job_id}/result")
def get_result(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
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
    asset_manifest_path = Path(job.output_file or "").parent / "assets" / "manifest.json"
    if asset_manifest_path.exists():
        asset_manifest = json.loads(asset_manifest_path.read_text(encoding="utf-8"))
        result["assets"] = asset_manifest.get("assets", [])
    audio_manifest_path = Path(job.output_file or "").parent / "audio" / "manifest.json"
    if audio_manifest_path.exists():
        audio_manifest = json.loads(audio_manifest_path.read_text(encoding="utf-8"))
        result["audio"] = {
            "audio_present": audio_manifest.get("audio_present", False),
            "narration_provider": audio_manifest.get("narration_provider"),
            "segments": audio_manifest.get("segments", []),
            "music": audio_manifest.get("music"),
            "mix": audio_manifest.get("mix"),
        }
        captions = audio_manifest.get("captions")
        if captions:
            result["captions"] = {
                "srt_url": f"/v1/jobs/{job.id}/captions/srt",
                "vtt_url": f"/v1/jobs/{job.id}/captions/vtt",
                "events": captions.get("events"),
            }
    qa_dir = Path(job.output_file or "").parent / "qa"
    technical_path = qa_dir / "technical_report.json"
    if technical_path.exists():
        technical = json.loads(technical_path.read_text(encoding="utf-8"))
        qa_summary = {
            "technical_passed": technical.get("passed", False),
            "failures": technical.get("failures", []),
        }
        creative_path = qa_dir / "creative_report.json"
        if creative_path.exists():
            creative = json.loads(creative_path.read_text(encoding="utf-8"))
            qa_summary["creative_passed"] = creative.get("passed")
            qa_summary["creative_summary"] = creative.get("summary")
            qa_summary["needs_human_review"] = not creative.get("passed", False)
        result["qa"] = qa_summary
    return result


@router.get("/jobs/{job_id}/download-url")
def get_download_url(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(require_api_key),
):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "completed":
        raise HTTPException(409, "Job is not completed")
    settings = get_settings()
    if not settings.signing_secret:
        raise HTTPException(400, "Signing secret is not configured")
    token, expires = create_download_token(
        job_id, settings.signing_secret, settings.signed_url_ttl_seconds
    )
    return {
        "url": f"/v1/jobs/{job_id}/video?token={token}",
        "expires_at": datetime.fromtimestamp(expires, tz=timezone.utc).isoformat(),
    }


@router.get("/jobs/{job_id}/video")
def get_video(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(verify_download_access),
):
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "completed":
        raise HTTPException(409, "Video is not ready")
    path = job.output_file
    if not path or not Path(path).exists():
        raise HTTPException(404, "Rendered file not found")
    return FileResponse(path, media_type="video/mp4", filename=f"{job_id}.mp4")


@router.get("/jobs/{job_id}/captions/{format}")
def get_captions(
    job_id: str,
    format: str,
    repo: JobRepository = Depends(get_job_repository),
    _: None = Depends(verify_download_access),
):
    if format not in ("srt", "vtt"):
        raise HTTPException(404, "Unknown caption format")
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "completed":
        raise HTTPException(409, "Captions are not ready")
    path = Path(job.output_file or "").parent / f"captions.{format}"
    if not path.exists():
        raise HTTPException(404, "Captions not generated for this job")
    media_type = "application/x-subrip" if format == "srt" else "text/vtt"
    return FileResponse(path, media_type=media_type, filename=f"{job_id}.{format}")
