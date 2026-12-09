from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
from pathlib import Path

from engine.config import get_settings
from engine.database.repositories import JobRepository
from engine.orchestration.state_machine import validate_transition

logger = logging.getLogger(__name__)


def split_script(script: str, max_scenes: int = 12) -> list[str]:
    """Temporary deterministic planner; AI scene planning arrives in Phase 4."""
    chunks = re.split(r"(?<=[.!?])\s+", script.strip())
    chunks = [chunk.strip() for chunk in chunks if chunk.strip()]
    return chunks[:max_scenes] or [script.strip()]


def remotion_project_dir() -> Path:
    settings = get_settings()
    return Path(__file__).resolve().parents[2] / "remotion"


def job_dir(job_id: str) -> Path:
    return Path(get_settings().renders_dir) / job_id


def render_job(job_id: str) -> None:
    """Render a queued job with Remotion. Intended to run in a worker process/thread."""
    settings = get_settings()
    repo = JobRepository()
    job: Job | None = repo.get(job_id)
    if job is None:
        logger.error("Render requested for unknown job", extra={"job_id": job_id})
        return
    if job.status not in ("queued", "failed"):
        logger.info(
            "Skipping render for job in non-queued state",
            extra={"job_id": job_id, "event": "render_skipped", "extra": {"status": job.status}},
        )
        return

    validate_transition(job.status, "rendering")
    repo.transition(job_id, "rendering", stage="render", attempts=job.attempts + 1)

    directory = job_dir(job_id)
    directory.mkdir(parents=True, exist_ok=True)
    props_path = directory / "input-props.json"
    output_path = directory / "video.mp4"
    props_path.write_text(
        json.dumps({"title": job.title, "scenes": job.scenes}), encoding="utf-8"
    )

    command = [
        "npx", "remotion", "render", "src/index.ts", "ScriptVideo",
        str(output_path), "--props", str(props_path),
        "--codec", "h264", "--log", "error",
    ]
    try:
        result = subprocess.run(
            command, cwd=remotion_project_dir(), capture_output=True, text=True,
            timeout=settings.render_timeout_seconds,
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout)[-5000:])
        checksum = _sha256(output_path)
        validate_transition("rendering", "completed")
        repo.transition(
            job_id, "completed", stage="packaging",
            output_file=str(output_path), output_checksum=checksum,
            renderer_version=f"remotion-{_remotion_version()}",
            error=None,
        )
        logger.info("Job rendered", extra={"job_id": job_id, "event": "render_completed"})
    except Exception as exc:
        validate_transition("rendering", "failed")
        repo.transition(job_id, "failed", stage="render", error=str(exc))
        logger.error("Render failed", extra={"job_id": job_id, "event": "render_failed"})


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _remotion_version() -> str:
    try:
        package_json = remotion_project_dir() / "package.json"
        return json.loads(package_json.read_text(encoding="utf-8")).get("version", "unknown")
    except Exception:
        return "unknown"
