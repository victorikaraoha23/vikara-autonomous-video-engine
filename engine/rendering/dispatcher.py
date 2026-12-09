from __future__ import annotations

import logging

from engine.database.repositories import JobRepository
from engine.orchestration.state_machine import validate_transition
from engine.rendering.pipeline import render_video_spec
from engine.rendering.remotion_renderer import job_dir, render_job as render_script_job

logger = logging.getLogger(__name__)


def render_job(job_id: str) -> None:
    """Dispatch a job to the right render path based on its stored request."""
    repo = JobRepository()
    job = repo.get(job_id)
    if job is None:
        logger.error("Render requested for unknown job", extra={"job_id": job_id})
        return
    if job.spec:
        _render_spec_job(job_id)
    else:
        render_script_job(job_id)


def _render_spec_job(job_id: str) -> None:
    from engine.animation.scene_spec import VideoSpec

    repo = JobRepository()
    job = repo.get(job_id)
    if job is None or job.status not in ("queued", "failed"):
        return
    validate_transition(job.status, "rendering")
    repo.transition(job_id, "rendering", stage="render", attempts=job.attempts + 1)
    try:
        spec = VideoSpec.model_validate(job.spec)
        result = render_video_spec(spec, job_dir(job_id))
        validate_transition("rendering", "completed")
        repo.transition(
            job_id, "completed", stage="packaging",
            output_file=result["output_file"],
            output_checksum=result["output_checksum"],
            renderer_version=result["renderer_version"],
            error=None,
        )
        logger.info("Spec job rendered", extra={"job_id": job_id, "event": "render_completed"})
    except Exception as exc:
        validate_transition("rendering", "failed")
        repo.transition(job_id, "failed", stage="render", error=str(exc))
        logger.error("Spec job render failed", extra={"job_id": job_id, "event": "render_failed"})
