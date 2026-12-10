from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.exc import IntegrityError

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
from engine.database.repositories import JobRepository, JobStageRepository
from engine.delivery.signing import create_download_token
from engine.delivery.webhooks import validate_callback_url
from engine.orchestration.state_machine import is_terminal, validate_transition

router = APIRouter()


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
    settings = get_settings()
    if payload.callback_url is not None:
        if settings.environment.lower() in {"production", "prod"} and not payload.callback_url.lower().startswith("https://"):
            raise HTTPException(422, "Production callback_url must use HTTPS")
        try:
            validate_callback_url(
                payload.callback_url,
                allow_private_networks=settings.webhook_allow_private_networks,
                allowed_hosts=set(settings.webhook_allowed_hosts),
            )
        except ValueError as exc:
            raise HTTPException(422, f"Invalid callback_url: {exc}") from exc
        if not settings.signing_secret or not settings.public_base_url:
            raise HTTPException(422, "Callbacks require VIKARA_SIGNING_SECRET and VIKARA_PUBLIC_BASE_URL")
        if settings.environment.lower() in {"production", "prod"} and not settings.webhook_allowed_hosts:
            raise HTTPException(422, "Production callbacks require VIKARA_WEBHOOK_ALLOWED_HOSTS")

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
    directed = payload.brief is not None or payload.script is not None
    job = Job(
        id=job_id,
        idempotency_key=payload.idempotency_key,
        status="queued",
        stage="direct" if directed else "render",
        title=payload.title or (payload.spec.title if payload.spec else "OpenMontage job"),
        request=payload.model_dump(),
        spec=payload.spec.model_dump() if payload.spec else None,
        scenes=[],
    )
    try:
        created = repo.create(job)
    except IntegrityError:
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
        raise

    return CreateJobResponse(
        job_id=created.id,
        status=created.status,
        progress=created.progress,
        status_url=f"/v1/jobs/{created.id}",
        result_url=f"/v1/jobs/{created.id}/result",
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
    request = job.request or {}
    retry_stage = "direct" if job.spec is None and (request.get("brief") or request.get("script")) else "render"
    updated = repo.transition(
        job_id,
        "queued",
        stage=retry_stage,
        error=None,
        next_attempt_at=None,
        attempts=0,
        claimed_by=None,
        heartbeat_at=None,
        cancel_requested=False,
    )
    if updated is None:
        raise HTTPException(409, "Job state changed before retry could be scheduled")
    return RetryJobResponse(job_id=job_id, status="queued")


@router.get("/jobs/{job_id}/result")
def get_result(
    job_id: str,
    token: str | None = None,
    x_api_key: str | None = Header(default=None),
    repo: JobRepository = Depends(get_job_repository),
):
    verify_download_access(job_id, token, x_api_key)
    job = repo.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "completed":
        raise HTTPException(409, f"Job is not completed (status: {job.status})")

    settings = get_settings()
    base_url = settings.public_base_url.rstrip("/")
    video_path = f"/v1/jobs/{job.id}/video"
    if token:
        video_path = f"{video_path}?token={token}"
    result = {
        "job_id": job.id,
        "status": job.status,
        "title": job.title,
        "video_url": f"{base_url}{video_path}" if base_url else video_path,
        "output_checksum": job.output_checksum,
        "renderer_version": job.renderer_version,
    }
    manifest_path = Path(job.output_file or "").parent / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        result["timeline"] = manifest.get("timeline")
        result["probed"] = manifest.get("probed")
    else:
        durations = [
            float(scene.get("duration_seconds", 0))
            for scene in (job.spec or {}).get("scenes", [])
        ]
        if durations:
            result["duration_seconds"] = round(sum(durations), 3)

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
    path = f"/v1/jobs/{job_id}/video?token={token}"
    base_url = settings.public_base_url.rstrip("/")
    return {
        "url": f"{base_url}{path}" if base_url else path,
        "expires_at": datetime.fromtimestamp(expires, tz=UTC).isoformat(),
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
