from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from engine.database.models import Job
from engine.database.repositories import JobRepository, JobSceneRepository, JobStageRepository
from engine.database.session import create_all, get_engine
from tests.conftest import reset_database


@pytest.fixture()
def repo() -> JobRepository:
    reset_database()
    create_all(get_engine())
    return JobRepository()


def _job(job_id: str, **kwargs) -> Job:
    defaults = dict(
        id=job_id,
        status="queued",
        stage="render",
        title="t",
        request={"script": "x"},
        scenes=[],
    )
    defaults.update(kwargs)
    return Job(**defaults)


def test_only_one_worker_can_claim_a_job(repo: JobRepository):
    repo.create(_job("job_1"))
    first = repo.claim_next_queued("worker_a")
    second = repo.claim_next_queued("worker_b")
    assert first is not None and first.claimed_by == "worker_a"
    assert second is None
    assert repo.get("job_1").status == "rendering"
    assert repo.get("job_1").attempts == 1


def test_claim_respects_next_attempt_at(repo: JobRepository):
    future = datetime.now(UTC) + timedelta(seconds=60)
    repo.create(_job("job_1", next_attempt_at=future))
    assert repo.claim_next_queued("worker_a") is None


def test_requeue_stale_recovers_expired_heartbeat(repo: JobRepository):
    stale_heartbeat = datetime.now(UTC) - timedelta(seconds=120)
    repo.create(
        _job(
            "job_1",
            status="rendering",
            claimed_by="dead",
            heartbeat_at=stale_heartbeat,
            attempts=1,
        )
    )
    assert repo.requeue_stale_jobs(heartbeat_ttl_seconds=60) == ["job_1"]
    job = repo.get("job_1")
    assert job.status == "queued"
    assert job.claimed_by is None
    assert job.heartbeat_at is None


def test_requeue_stale_fails_exhausted_jobs(repo: JobRepository):
    stale_heartbeat = datetime.now(UTC) - timedelta(seconds=120)
    repo.create(
        _job(
            "job_1",
            status="rendering",
            claimed_by="dead",
            heartbeat_at=stale_heartbeat,
            attempts=3,
            max_attempts=3,
        )
    )
    repo.requeue_stale_jobs(heartbeat_ttl_seconds=60)
    job = repo.get("job_1")
    assert job.status == "failed"
    assert job.error is not None


def test_requeue_stale_cancels_a_job_with_pending_cancellation(repo: JobRepository):
    stale_heartbeat = datetime.now(UTC) - timedelta(seconds=120)
    repo.create(
        _job(
            "job_cancelled",
            status="rendering",
            claimed_by="dead",
            heartbeat_at=stale_heartbeat,
            cancel_requested=True,
        )
    )
    assert repo.requeue_stale_jobs(heartbeat_ttl_seconds=60) == ["job_cancelled"]
    job = repo.get("job_cancelled")
    assert job.status == "cancelled"
    assert job.completed_at is not None


def test_requeue_stale_ignores_fresh_heartbeats(repo: JobRepository):
    repo.create(
        _job(
            "job_1",
            status="rendering",
            claimed_by="worker",
            heartbeat_at=datetime.now(UTC),
        )
    )
    assert repo.requeue_stale_jobs(heartbeat_ttl_seconds=60) == []
    assert repo.get("job_1").status == "rendering"


def test_request_cancel_sets_flag_without_bypassing_worker(repo: JobRepository):
    repo.create(_job("job_queued"))
    assert repo.request_cancel("job_queued") is True
    queued = repo.get("job_queued")
    assert queued.status == "queued"
    assert queued.cancel_requested is True
    assert repo.request_cancel("job_queued") is False

    repo.create(_job("job_rendering", status="rendering", claimed_by="worker"))
    assert repo.request_cancel("job_rendering") is True
    rendering = repo.get("job_rendering")
    assert rendering.status == "rendering"
    assert rendering.cancel_requested is True

    assert repo.request_cancel("missing") is False


def test_stage_lifecycle(repo: JobRepository):
    stages = JobStageRepository()
    stages.upsert_started("job_1", "render", input_hash="abc")
    stages.upsert_started("job_1", "render", input_hash="abc")
    stages.mark_completed("job_1", "render", output_file="/tmp/x.mp4")
    records = stages.get_stages("job_1")
    assert len(records) == 1
    assert records[0].status == "completed"
    assert records[0].attempts == 2


def test_scene_checkpoint_reuse(repo: JobRepository):
    scenes = JobSceneRepository()
    scenes.record_completed("job_1", "scene_001", "hash1", "blender", "/tmp/scene.mp4")
    found = scenes.get_completed("job_1", "scene_001", "hash1")
    assert found is not None and found.output_file == "/tmp/scene.mp4"
    assert scenes.get_completed("job_1", "scene_001", "hash2") is None
    scenes.record_failure("job_1", "scene_002", "boom")
    assert JobStageRepository().get_stages("job_1") == []
