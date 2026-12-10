from __future__ import annotations

from threading import Event

import pytest
from fastapi.testclient import TestClient

from api.app.main import app
from engine.config import get_settings
from engine.database.repositories import JobRepository
from tests.conftest import make_client


@pytest.fixture()
def client() -> TestClient:
    return make_client()


SPEC = {
    "title": "Spec mode",
    "width": 320,
    "height": 568,
    "fps": 30,
    "scenes": [
        {
            "type": "remotion_typography",
            "scene_id": "scene_001",
            "duration_seconds": 1.0,
            "title": "Spec mode works.",
        }
    ],
}


def test_health_and_readiness(client: TestClient):
    assert client.get("/v1/health").json()["status"] == "ok"
    ready = client.get("/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] is True


def test_create_job_returns_immediately_and_uses_director(client: TestClient):
    response = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    )
    assert response.status_code == 202
    body = response.json()
    assert body["job_id"].startswith("job_")
    assert body["status"] == "queued"
    job = JobRepository().get(body["job_id"])
    assert job.stage == "direct"
    assert job.scenes == []


def test_idempotency_key_reuses_existing_job(client: TestClient):
    payload = {
        "script": "Ideas become stories. Stories become motion.",
        "idempotency_key": "n8n-run-42",
    }
    first = client.post("/v1/jobs", json=payload)
    second = client.post("/v1/jobs", json=payload)
    assert first.status_code == second.status_code == 202
    assert first.json()["job_id"] == second.json()["job_id"]


def test_short_form_defaults_to_portrait_dimensions(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "A short explainer for a curious audience."}
    ).json()["job_id"]
    job = JobRepository().get(job_id)
    assert job.request["width"] == 1080
    assert job.request["height"] == 1920
    assert job.request["target_seconds"] == 30.0


def test_create_job_rejects_short_script_and_multiple_inputs(client: TestClient):
    assert client.post("/v1/jobs", json={"script": "short"}).status_code == 422
    assert client.post(
        "/v1/jobs",
        json={"brief": "A sufficiently long brief.", "script": "A sufficiently long script."},
    ).status_code == 422


def test_create_job_with_spec_persists_spec(client: TestClient):
    response = client.post("/v1/jobs", json={"spec": SPEC})
    assert response.status_code == 202
    job = JobRepository().get(response.json()["job_id"])
    assert job.spec["title"] == "Spec mode"
    assert job.stage == "render"
    assert job.scenes == []


def test_create_job_rejects_invalid_spec_and_fps(client: TestClient):
    assert client.post("/v1/jobs", json={"spec": dict(SPEC, fps=90)}).status_code == 422
    assert client.post(
        "/v1/jobs", json={"brief": "A sufficiently long brief.", "fps": 45}
    ).status_code == 422


def test_brief_job_is_queued_for_director(client: TestClient):
    response = client.post(
        "/v1/jobs",
        json={"brief": "A short video explaining time dilation.", "title": "Time"},
    )
    assert response.status_code == 202
    job = JobRepository().get(response.json()["job_id"])
    assert job.stage == "direct"


def test_get_job_events_and_missing_job(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    assert client.get(f"/v1/jobs/{job_id}").status_code == 200
    events = client.get(f"/v1/jobs/{job_id}/events")
    assert events.status_code == 200
    assert events.json()[0]["event"] == "job_created"
    assert client.get(f"/v1/jobs/{job_id}/stages").status_code == 200
    assert client.get("/v1/jobs/job_unknown").status_code == 404


def test_cancel_is_cooperative_and_idempotent(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    response = client.post(f"/v1/jobs/{job_id}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    assert response.json()["cancel_requested"] is True
    assert client.post(f"/v1/jobs/{job_id}/cancel").status_code == 409


def test_video_and_result_not_ready_before_completion(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    assert client.get(f"/v1/jobs/{job_id}/video").status_code == 409
    assert client.get(f"/v1/jobs/{job_id}/result").status_code == 409


def test_manual_retry_resets_attempt_budget(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Retry this script through the director."}
    ).json()["job_id"]
    repo = JobRepository()
    repo.transition(job_id, "rendering", stage="direct", attempts=3)
    failed = repo.transition(job_id, "failed", stage="direct", error="provider unavailable")
    assert failed is not None and failed.completed_at is not None
    response = client.post(f"/v1/jobs/{job_id}/retry")
    assert response.status_code == 200
    retried = repo.get(job_id)
    assert retried.status == "queued"
    assert retried.stage == "direct"
    assert retried.attempts == 0
    assert retried.completed_at is None


def test_legacy_endpoints_preserved(client: TestClient):
    response = client.post(
        "/jobs", json={"script": "Ideas become stories. Stories become motion."}
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert client.get(f"/jobs/{job_id}").status_code == 200
    assert client.get("/health").status_code == 200


def test_api_key_enforced_when_configured(client: TestClient):
    settings = get_settings()
    settings.api_key = "secret-key"
    try:
        assert client.post("/v1/jobs", json={"script": "Ideas become stories here."}).status_code == 401
        assert client.get("/v1/ready").status_code == 200
        assert client.get("/v1/jobs/job_missing").status_code == 401
        assert client.post(
            "/v1/jobs",
            json={"script": "Ideas become stories here."},
            headers={"X-API-Key": "secret-key"},
        ).status_code == 202
        assert client.post(
            "/jobs",
            json={"script": "Ideas become stories here."},
            headers={"X-API-Key": "secret-key"},
        ).status_code == 202
    finally:
        settings.api_key = None


def test_inline_worker_lifecycle_is_managed_by_api(monkeypatch):
    from engine.orchestration import worker as worker_module

    started = Event()
    stopped = Event()

    class FakeWorker:
        def __init__(self):
            self.stop_event = Event()

        def run(self):
            started.set()
            self.stop_event.wait(timeout=5)
            stopped.set()

        def stop(self):
            self.stop_event.set()

    monkeypatch.setattr(get_settings(), "inline_worker", True)
    monkeypatch.setattr(worker_module, "Worker", FakeWorker)
    with TestClient(app):
        assert started.wait(timeout=2)
    assert stopped.wait(timeout=2)
