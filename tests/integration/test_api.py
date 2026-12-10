from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.app import routes


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    from tests.conftest import make_client

    monkeypatch.setattr(routes.jobs, "_spawn_render", lambda job_id: None)
    return make_client()


def test_health(client: TestClient):
    response = client.get("/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "vikara-video-engine"


def test_ready(client: TestClient):
    response = client.get("/v1/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["database"] is True


def test_create_job_returns_immediately(client: TestClient):
    response = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    )
    assert response.status_code == 202
    body = response.json()
    assert body["job_id"].startswith("job_")
    assert body["status"] == "queued"
    assert body["status_url"] == f"/v1/jobs/{body['job_id']}"


def test_create_job_rejects_short_script(client: TestClient):
    response = client.post("/v1/jobs", json={"script": "short"})
    assert response.status_code == 422


def test_idempotency_key_reuses_job(client: TestClient):
    payload = {
        "script": "Ideas become stories. Stories become motion.",
        "idempotency_key": "n8n-run-42",
    }
    first = client.post("/v1/jobs", json=payload)
    second = client.post("/v1/jobs", json=payload)
    assert first.json()["job_id"] == second.json()["job_id"]


def test_get_job_status(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    status = client.get(f"/v1/jobs/{job_id}")
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "queued"
    assert body["scenes"] == ["Ideas become stories.", "Stories become motion."]


def test_get_missing_job_404(client: TestClient):
    assert client.get("/v1/jobs/job_unknown").status_code == 404


def test_job_events_recorded(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    events = client.get(f"/v1/jobs/{job_id}/events")
    assert events.status_code == 200
    assert events.json()[0]["event"] == "job_created"


def test_cancel_queued_job(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    cancelled = client.post(f"/v1/jobs/{job_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert client.post(f"/v1/jobs/{job_id}/cancel").status_code == 409


def test_video_not_ready_before_completion(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    assert client.get(f"/v1/jobs/{job_id}/video").status_code == 409


def test_result_requires_completion(client: TestClient):
    job_id = client.post(
        "/v1/jobs", json={"script": "Ideas become stories. Stories become motion."}
    ).json()["job_id"]
    assert client.get(f"/v1/jobs/{job_id}/result").status_code == 409


def test_legacy_endpoints_preserved(client: TestClient):
    response = client.post(
        "/jobs", json={"script": "Ideas become stories. Stories become motion."}
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert client.get(f"/jobs/{job_id}").status_code == 200
    assert client.get("/health").status_code == 200


def test_api_key_enforced_when_configured(client: TestClient, monkeypatch):
    from engine.config import get_settings

    get_settings().api_key = "secret-key"
    try:
        assert client.post("/v1/jobs", json={"script": "Ideas become stories here."}).status_code == 401
        assert (
            client.post(
                "/v1/jobs",
                json={"script": "Ideas become stories here."},
                headers={"X-API-Key": "wrong"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/v1/jobs",
                json={"script": "Ideas become stories here."},
                headers={"X-API-Key": "secret-key"},
            ).status_code
            == 202
        )
    finally:
        get_settings().api_key = None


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


def test_create_job_with_spec_persists_spec(client: TestClient):
    response = client.post("/v1/jobs", json={"spec": SPEC})
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    status = client.get(f"/v1/jobs/{job_id}")
    assert status.status_code == 200
    assert status.json()["scenes"] == []


def test_create_job_requires_script_or_spec(client: TestClient):
    response = client.post("/v1/jobs", json={"title": "empty"})
    assert response.status_code == 422


def test_create_job_rejects_invalid_spec(client: TestClient):
    bad = dict(SPEC, fps=90)
    response = client.post("/v1/jobs", json={"spec": bad})
    assert response.status_code == 422


def test_create_brief_job_queued_for_director(client: TestClient):
    response = client.post(
        "/v1/jobs",
        json={"brief": "A short video explaining time dilation.", "title": "Time"},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    status = client.get(f"/v1/jobs/{job_id}")
    assert status.status_code == 200
    assert status.json()["stage"] == "direct"
    assert status.json()["scenes"] == []


def test_create_job_rejects_multiple_inputs(client: TestClient):
    response = client.post(
        "/v1/jobs",
        json={"brief": "A brief about something.", "script": "A script that is long enough."},
    )
    assert response.status_code == 422


def test_create_job_rejects_brief_with_use_director_flag(client: TestClient):
    response = client.post(
        "/v1/jobs",
        json={"brief": "A brief about something.", "use_director": True},
    )
    assert response.status_code == 422


def test_create_job_rejects_unsupported_fps(client: TestClient):
    response = client.post(
        "/v1/jobs",
        json={"brief": "A brief about something.", "fps": 45},
    )
    assert response.status_code == 422
