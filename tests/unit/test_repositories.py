from __future__ import annotations

import pytest

from engine.database.models import Job
from engine.database.repositories import JobRepository
from engine.database.session import create_all, get_engine, init_engine
from engine.orchestration.state_machine import validate_transition

from tests.conftest import reset_database

from engine.config import get_settings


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
        scenes=["a"],
    )
    defaults.update(kwargs)
    return Job(**defaults)


def test_create_and_get(repo: JobRepository):
    repo.create(_job("job_1"))
    fetched = repo.get("job_1")
    assert fetched is not None
    assert fetched.status == "queued"
    assert fetched.to_dict()["job_id"] == "job_1"


def test_idempotency_lookup(repo: JobRepository):
    repo.create(_job("job_1", idempotency_key="abc"))
    repo.create(_job("job_2", idempotency_key="def"))
    found = repo.get_by_idempotency_key("abc")
    assert found is not None
    assert found.id == "job_1"
    assert repo.get_by_idempotency_key("missing") is None


def test_duplicate_idempotency_rejected(repo: JobRepository):
    repo.create(_job("job_1", idempotency_key="abc"))
    with pytest.raises(Exception):
        repo.create(_job("job_2", idempotency_key="abc"))


def test_transition_records_event(repo: JobRepository):
    repo.create(_job("job_1"))
    validate_transition("queued", "rendering")
    repo.transition("job_1", "rendering", stage="render")
    validate_transition("rendering", "completed")
    repo.transition("job_1", "completed", stage="packaging")
    job = repo.get("job_1")
    assert job.status == "completed"
    assert job.completed_at is not None
    events = repo.get_events("job_1")
    assert [e.event for e in events] == ["job_created", "job_updated", "job_updated"]


def test_events_are_append_only(repo: JobRepository):
    repo.create(_job("job_1"))
    repo.add_event("job_1", "custom_event", detail={"k": "v"})
    events = repo.get_events("job_1")
    assert len(events) == 2
    assert events[-1].detail == {"k": "v"}
