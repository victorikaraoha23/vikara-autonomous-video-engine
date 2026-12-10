from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import engine.rendering.pipeline as pipeline_module
from engine.animation.scene_spec import VideoSpec
from engine.database.models import Job
from engine.database.repositories import JobRepository, JobSceneRepository
from engine.database.session import create_all, get_engine
from engine.orchestration.worker import Worker
from engine.rendering.blender_renderer import blender_available
from engine.rendering.checkpoints import scene_input_hash
from engine.rendering.remotion_renderer import remotion_project_dir
from tests.conftest import reset_database

REMOTION_INSTALLED = (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()
BLENDER_READY = blender_available()
needs_renderers = pytest.mark.skipif(
    not (REMOTION_INSTALLED and BLENDER_READY),
    reason="Remotion node_modules or Blender binary not available",
)


def _spec_job(job_id: str = "job_spec1", **overrides) -> Job:
    data = dict(
        id=job_id,
        status="queued",
        stage="render",
        title="worker test",
        request={"spec": True},
        scenes=[],
        spec={
            "title": "Worker test",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Worker pipeline.",
                }
            ],
        },
    )
    data.update(overrides)
    return Job(**data)


def _two_scene_spec() -> dict:
    return {
        "title": "Cancel test",
        "width": 320,
        "height": 568,
        "fps": 30,
        "scenes": [
            {
                "type": "remotion_typography",
                "scene_id": "scene_001",
                "duration_seconds": 1.0,
                "title": "First scene.",
            },
            {
                "type": "remotion_typography",
                "scene_id": "scene_002",
                "duration_seconds": 1.0,
                "title": "Second scene.",
            },
        ],
    }


@pytest.fixture()
def worker() -> Worker:
    reset_database()
    create_all(get_engine())
    return Worker(worker_id="test-worker")


@needs_renderers
def test_worker_executes_queued_spec_job(worker: Worker):
    repo = JobRepository()
    repo.create(_spec_job())
    job = repo.claim_next_queued(worker.worker_id)
    assert job is not None
    worker.process_job(job.id)
    finished = repo.get(job.id)
    assert finished.status == "completed"
    assert finished.output_file and Path(finished.output_file).exists()
    stages = {s.stage: s.status for s in worker.stages.get_stages(job.id)}
    assert stages == {
        "validate": "completed",
        "assets": "completed",
        "audio": "completed",
        "qa": "completed",
        "render": "completed",
    }


@needs_renderers
def test_worker_reuses_scene_checkpoints_on_retry(worker: Worker, monkeypatch):
    repo = JobRepository()
    scenes = JobSceneRepository()
    repo.create(_spec_job("job_retry"))
    job = repo.claim_next_queued(worker.worker_id)
    worker.process_job(job.id)
    assert repo.get(job.id).status == "completed"

    spec = VideoSpec.model_validate(repo.get(job.id).spec)
    input_hash = scene_input_hash(
        spec.scenes[0], {"width": spec.width, "height": spec.height, "fps": spec.fps}
    )
    record = scenes.get_completed(job.id, "scene_001", input_hash)
    assert record is not None

    repo.update(job.id, status="failed", claimed_by=None, heartbeat_at=None)
    repo.transition(job.id, "queued", stage="render", error=None, attempts=0)

    def explode(*args, **kwargs):
        raise AssertionError("renderer must not run when checkpoint exists")

    monkeypatch.setattr(pipeline_module, "render_typography_scene", explode)
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(job.id)
    assert finished.status == "completed"


@needs_renderers
def test_worker_requeues_then_fails_after_budget(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(_spec_job("job_flaky", max_attempts=2))
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        raise RuntimeError("simulated renderer crash")

    monkeypatch.setattr(pipeline_module, "render_typography_scene", flaky)

    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    after_first = repo.get(claimed.id)
    assert after_first.status == "queued"
    assert after_first.next_attempt_at is not None
    assert worker.stages.get_stages(claimed.id)[-1].status == "retrying"

    repo.update(claimed.id, next_attempt_at=None)
    claimed_again = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed_again.id)
    finished = repo.get(claimed.id)
    assert finished.status == "failed"
    assert finished.attempts == 2
    assert "simulated renderer crash" in finished.error
    assert calls["n"] == 2


def test_invalid_spec_fails_without_retry(worker: Worker):
    repo = JobRepository()
    repo.create(_spec_job("job_bad", spec={"nonsense": True}))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "failed"
    assert finished.attempts == 1
    assert "Invalid video spec" in finished.error


def test_cancel_during_render(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(_spec_job("job_cancel", spec=_two_scene_spec()))
    claimed = repo.claim_next_queued(worker.worker_id)

    def render_first_then_cancel(*args, **kwargs):
        repo.request_cancel(claimed.id)

    monkeypatch.setattr(pipeline_module, "render_typography_scene", render_first_then_cancel)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "cancelled"


def test_stale_job_recovery(worker: Worker):
    repo = JobRepository()
    stale = datetime.now(timezone.utc) - timedelta(seconds=300)
    repo.create(_spec_job("job_stale", status="rendering", claimed_by="dead-worker", heartbeat_at=stale))
    requeued = worker.recover_stale_jobs()
    assert "job_stale" in requeued
    assert repo.get("job_stale").status == "queued"
