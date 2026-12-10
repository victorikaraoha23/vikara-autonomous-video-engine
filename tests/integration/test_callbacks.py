from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import routes
from api.app.core.config import get_settings
from engine.database.repositories import JobRepository, WebhookDeliveryRepository
from engine.orchestration.worker import Worker
from tests.conftest import make_client, reset_database

SCRIPT = "Ideas become stories. Stories become motion."


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    monkeypatch.setattr(routes.jobs, "_spawn_render", lambda job_id: None)
    return make_client()


@pytest.fixture()
def completed_job(client: TestClient, tmp_path: Path) -> str:
    reset_database()
    job_id = client.post("/v1/jobs", json={"script": SCRIPT}).json()["job_id"]
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake mp4 bytes")
    JobRepository().transition(
        job_id,
        "completed",
        stage="packaging",
        output_file=str(video),
        output_checksum="sha256:deadbeef",
        error=None,
    )
    return job_id


def _secure_settings(monkeypatch, *, api_key="api-secret", signing_secret="sign-secret"):
    settings = get_settings()
    monkeypatch.setattr(settings, "api_key", api_key)
    monkeypatch.setattr(settings, "signing_secret", signing_secret)


# --- callback_url submission ---


def test_create_job_with_callback_url_persisted(client: TestClient):
    reset_database()
    response = client.post(
        "/v1/jobs",
        json={"script": SCRIPT, "callback_url": "https://n8n.example.com/hook"},
    )
    assert response.status_code == 202
    job = JobRepository().get(response.json()["job_id"])
    assert job is not None
    assert job.request["callback_url"] == "https://n8n.example.com/hook"


def test_create_job_rejects_bad_callback_scheme(client: TestClient):
    response = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": "ftp://n8n.example.com"}
    )
    assert response.status_code == 422
    assert "callback_url" in response.json()["detail"]


def test_create_job_rejects_private_callback_when_disallowed(
    client: TestClient, monkeypatch
):
    monkeypatch.setattr(get_settings(), "webhook_allow_private_networks", False)
    response = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": "http://127.0.0.1:5678/hook"}
    )
    assert response.status_code == 422


def test_completed_job_schedules_callback_delivery(client: TestClient, tmp_path: Path):
    reset_database()
    body = {
        "script": SCRIPT,
        "callback_url": "https://n8n.example.com/hook",
    }
    job_id = client.post("/v1/jobs", json=body).json()["job_id"]
    jobs = JobRepository()
    jobs.transition(job_id, "rendering", stage="render", error=None)
    jobs.transition(
        job_id,
        "completed",
        stage="packaging",
        output_file=str(tmp_path / "video.mp4"),
        error=None,
    )
    Worker()._schedule_callback(jobs.get(job_id), "completed")
    repo = WebhookDeliveryRepository()
    deliveries = repo.list_for_job(job_id)
    assert len(deliveries) == 1
    assert deliveries[0].status == "pending"
    assert deliveries[0].payload["status"] == "completed"
    assert deliveries[0].payload["job_id"] == job_id
    assert deliveries[0].payload["video_url"] == f"/v1/jobs/{job_id}/video"


# --- download URL flow ---


def test_download_url_flow(client: TestClient, completed_job: str, monkeypatch):
    _secure_settings(monkeypatch)
    response = client.get(
        f"/v1/jobs/{completed_job}/download-url", headers={"X-API-Key": "api-secret"}
    )
    assert response.status_code == 200
    body = response.json()
    assert "token=" in body["url"]
    assert body["expires_at"].endswith("+00:00")

    video = client.get(body["url"])
    assert video.status_code == 200
    assert video.content == b"fake mp4 bytes"

    unauthenticated = client.get(f"/v1/jobs/{completed_job}/video")
    assert unauthenticated.status_code == 401

    from engine.delivery.signing import create_download_token

    other_token, _ = create_download_token("job_other", "sign-secret", 300)
    assert (
        client.get(f"/v1/jobs/{completed_job}/video?token={other_token}").status_code
        == 401
    )


def test_video_download_via_api_key(client: TestClient, completed_job: str, monkeypatch):
    _secure_settings(monkeypatch)
    assert (
        client.get(
            f"/v1/jobs/{completed_job}/video", headers={"X-API-Key": "api-secret"}
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/v1/jobs/{completed_job}/video", headers={"X-API-Key": "wrong"}
        ).status_code
        == 401
    )


def test_download_url_requires_job_completed(client: TestClient, monkeypatch):
    reset_database()
    _secure_settings(monkeypatch)
    job_id = client.post(
        "/v1/jobs", json={"script": SCRIPT}, headers={"X-API-Key": "api-secret"}
    ).json()["job_id"]
    assert (
        client.get(
            f"/v1/jobs/{job_id}/download-url", headers={"X-API-Key": "api-secret"}
        ).status_code
        == 409
    )
    assert (
        client.get(
            "/v1/jobs/job_missing/download-url", headers={"X-API-Key": "api-secret"}
        ).status_code
        == 404
    )


def test_download_url_requires_signing_secret(client: TestClient, completed_job: str, monkeypatch):
    _secure_settings(monkeypatch, signing_secret="")
    response = client.get(
        f"/v1/jobs/{completed_job}/download-url", headers={"X-API-Key": "api-secret"}
    )
    assert response.status_code == 400


def test_open_mode_allows_video_without_auth(client: TestClient, completed_job: str):
    assert client.get(f"/v1/jobs/{completed_job}/video").status_code == 200


def test_non_download_endpoints_require_api_key(client: TestClient, monkeypatch):
    reset_database()
    _secure_settings(monkeypatch)
    job_id = client.post(
        "/v1/jobs",
        json={"script": SCRIPT},
        headers={"X-API-Key": "api-secret"},
    ).json()["job_id"]
    assert client.post("/v1/jobs", json={"script": SCRIPT}).status_code == 401
    assert client.get(f"/v1/jobs/{job_id}").status_code == 401
    assert client.get(f"/v1/jobs/{job_id}/events").status_code == 401
    assert client.get(f"/v1/jobs/{job_id}/stages").status_code == 401
    assert client.post(f"/v1/jobs/{job_id}/cancel").status_code == 401
    assert client.post(f"/v1/jobs/{job_id}/retry").status_code == 401
    assert client.get(f"/v1/jobs/{job_id}/result").status_code == 401
    assert (
        client.get(f"/v1/jobs/{job_id}", headers={"X-API-Key": "api-secret"}).status_code
        == 200
    )
