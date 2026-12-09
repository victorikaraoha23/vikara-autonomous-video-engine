from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
from pathlib import Path

from engine.animation.scene_spec import TypographyScene
from engine.animation.timeline import TimelineEntry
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
    return Path(__file__).resolve().parents[2] / "remotion"


def job_dir(job_id: str) -> Path:
    return Path(get_settings().renders_dir) / job_id


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def remotion_version() -> str:
    try:
        package_json = remotion_project_dir() / "package.json"
        return json.loads(package_json.read_text(encoding="utf-8")).get("version", "unknown")
    except Exception:
        return "unknown"


def _run_remotion(command: list[str]) -> None:
    from engine.rendering.blender_renderer import _render_env

    result = subprocess.run(
        command, cwd=remotion_project_dir(), capture_output=True, text=True,
        timeout=get_settings().render_timeout_seconds, env=_render_env(),
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout)[-5000:])


def render_typography_scene(
    scene: TypographyScene,
    entry: TimelineEntry,
    spec_meta: dict,
    output_path: Path,
) -> Path:
    """Render one validated typography scene via the SceneClip composition."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    props_path = output_path.parent / f"{scene.scene_id}_props.json"
    props_path.write_text(
        json.dumps(
            {
                "scene": scene.model_dump(),
                "fps": spec_meta["fps"],
                "width": spec_meta["width"],
                "height": spec_meta["height"],
            }
        ),
        encoding="utf-8",
    )
    logger.info(
        "Rendering Remotion scene",
        extra={"extra": {"scene_id": scene.scene_id, "frames": entry.duration_frames}},
    )
    _run_remotion(
        [
            "npx", "remotion", "render", "src/index.ts", "SceneClip",
            str(output_path), "--props", str(props_path), "--log", "error",
        ]
    )
    if not output_path.exists():
        raise RuntimeError(f"Remotion produced no output for {scene.scene_id}")
    return output_path


def render_job(job_id: str) -> None:
    """Legacy script-mode render path (Phase 1 behaviour)."""
    repo = JobRepository()
    job = repo.get(job_id)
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

    try:
        _run_remotion(
            [
                "npx", "remotion", "render", "src/index.ts", "ScriptVideo",
                str(output_path), "--props", str(props_path),
                "--codec", "h264", "--log", "error",
            ]
        )
        validate_transition("rendering", "completed")
        repo.transition(
            job_id, "completed", stage="packaging",
            output_file=str(output_path), output_checksum=_sha256(output_path),
            renderer_version=f"remotion-{remotion_version()}",
            error=None,
        )
        logger.info("Job rendered", extra={"job_id": job_id, "event": "render_completed"})
    except Exception as exc:
        validate_transition("rendering", "failed")
        repo.transition(job_id, "failed", stage="render", error=str(exc))
        logger.error("Render failed", extra={"job_id": job_id, "event": "render_failed"})
