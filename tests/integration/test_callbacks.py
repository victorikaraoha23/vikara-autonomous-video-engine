from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from api.app.core.config import get_settings
from engine.database.repositories import JobRepository, WebhookDeliveryRepository
from engine.delivery.signing import verify_download_token
from engine.delivery.webhooks import WebhookDispatcher
from engine.orchestration.worker import Worker
from tests.conftest import make_client, reset_database

SCRIPT = "Ideas become stories. Stories become motion."
CALLBACK_URL = "https://n8n.example.com/hook"
BASE_URL = "https://engine.example.com"
SIGNING_SECRET = "test-signing-secret-with-at-least-32-characters"


@pytest.fixture()
def client(monkeypatch) -> TestClient:
    settings = get_settings()
    monkeypatch.setattr(settings, "signing_secret", SIGNING_SECRET)
    monkeypatch.setattr(settings, "public_base_url", BASE_URL)
    monkeypatch.setattr(settings, "webhook_allowed_hosts", ["n8n.example.com"])
    monkeypatch.setattr(settings, "webhook_allow_private_networks", True)
    return make_client()


@pytest.fixture()
def completed_job(client: TestClient, tmp_path: Path) -> str:
    reset_database()
    job_id = client.post("/v1/jobs", json={"script": SCRIPT}).json()["job_id"]
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake mp4 bytes")
    repo = JobRepository()
    repo.transition(job_id, "rendering", stage="direct")
    repo.transition(
        job_id,
        "completed",
        stage="packaging",
        output_file=str(video),
        output_checksum="sha256:deadbeef",
    )
    return job_id


def _secure_settings(monkeypatch, *, api_key="api-secret"):
    settings = get_settings()
    monkeypatch.setattr(settings, "api_key", api_key)
    monkeypatch.setattr(settings, "signing_secret", SIGNING_SECRET)
    monkeypatch.setattr(settings, "public_base_url", BASE_URL)
    monkeypatch.setattr(settings, "webhook_allowed_hosts", ["n8n.example.com"])
    monkeypatch.setattr(settings, "webhook_allow_private_networks", True)


def test_create_job_with_callback_url_persisted(client: TestClient):
    response = client.post("/v1/jobs", json={"script": SCRIPT, "callback_url": CALLBACK_URL})
    assert response.status_code == 202
    job = JobRepository().get(response.json()["job_id"])
    assert job.request["callback_url"] == CALLBACK_URL


def test_create_job_rejects_bad_callback_scheme(client: TestClient):
    response = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": "ftp://n8n.example.com"}
    )
    assert response.status_code == 422


def test_create_job_rejects_unlisted_callback_host(client: TestClient):
    response = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": "https://evil.example.com/hook"}
    )
    assert response.status_code == 422


def test_create_job_rejects_private_callback_when_disallowed(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_allow_private_networks", False)
    response = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": "http://127.0.0.1:5678/hook"}
    )
    assert response.status_code == 422


def test_production_rejects_http_callback_url(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    response = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": "http://n8n.example.com/hook"}
    )
    assert response.status_code == 422
    assert "must use HTTPS" in response.json()["detail"]


def test_completed_job_schedules_callback_without_persisting_download_tokens(
    client: TestClient, tmp_path: Path
):
    reset_database()
    job_id = client.post(
        "/v1/jobs", json={"script": SCRIPT, "callback_url": CALLBACK_URL}
    ).json()["job_id"]
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake")
    repo = JobRepository()
    repo.transition(job_id, "rendering", stage="direct")
    repo.update(job_id, output_file=str(video), output_checksum="sha256:deadbeef")
    completed = repo.transition(job_id, "completed", stage="packaging")
    Worker()._schedule_callback(completed, "completed")
    delivery = WebhookDeliveryRepository().list_for_job(job_id)[0]
    assert delivery.status == "pending"
    assert delivery.payload["video_url"] is None
    assert delivery.payload["result_url"] is None


def test_dispatcher_generates_signed_urls_at_delivery_time(
    client: TestClient, completed_job: str, monkeypatch
):
    _secure_settings(monkeypatch)
    job = JobRepository().get(completed_job)
    job.request = {**job.request, "callback_url": CALLBACK_URL}
    job = JobRepository().update(completed_job, request=job.request)
    Worker()._schedule_callback(job, "completed")
    delivery = WebhookDeliveryRepository().list_for_job(completed_job)[0]
    assert delivery.payload["video_url"] is None

    received = {}

    def handler(request: httpx.Request) -> httpx.Response:
        received.update(json.loads(request.content))
        return httpx.Response(200)

    dispatcher = WebhookDispatcher(
        WebhookDeliveryRepository(),
        secret=SIGNING_SECRET,
        transport=httpx.MockTransport(handler),
        allow_private_networks=True,
        allowed_hosts={"n8n.example.com"},
        public_base_url=BASE_URL,
        signed_url_ttl_seconds=300,
    )
    assert dispatcher.run_once() == 1
    video_url = urlparse(received["video_url"])
    result_url = urlparse(received["result_url"])
    video_token = parse_qs(video_url.query)["token"][0]
    result_token = parse_qs(result_url.query)["token"][0]
    assert verify_download_token(video_token, completed_job, SIGNING_SECRET)
    assert verify_download_token(result_token, completed_job, SIGNING_SECRET)


def test_download_url_and_result_flow(client: TestClient, completed_job: str, monkeypatch):
    _secure_settings(monkeypatch)
    response = client.get(
        f"/v1/jobs/{completed_job}/download-url", headers={"X-API-Key": "api-secret"}
    )
    assert response.status_code == 200
    url = urlparse(response.json()["url"])
    token = parse_qs(url.query)["token"][0]
    video = client.get(f"{url.path}?{url.query}")
    assert video.status_code == 200
    assert video.content == b"fake mp4 bytes"

    result = client.get(f"/v1/jobs/{completed_job}/result?token={token}")
    assert result.status_code == 200
    assert result.json()["video_url"].startswith(f"{BASE_URL}/")
    assert f"token={token}" in result.json()["video_url"]
    assert client.get(f"/v1/jobs/{completed_job}/video").status_code == 401


def test_video_download_via_api_key(client: TestClient, completed_job: str, monkeypatch):
    _secure_settings(monkeypatch)
    assert client.get(
        f"/v1/jobs/{completed_job}/video", headers={"X-API-Key": "api-secret"}
    ).status_code == 200
    assert client.get(
        f"/v1/jobs/{completed_job}/video", headers={"X-API-Key": "wrong"}
    ).status_code == 401


def test_download_url_requires_completed_job_and_signing_secret(
    client: TestClient, monkeypatch
):
    _secure_settings(monkeypatch)
    job_id = client.post("/v1/jobs", json={"script": SCRIPT}).json()["job_id"]
    headers = {"X-API-Key": "api-secret"}
    assert client.get(f"/v1/jobs/{job_id}/download-url", headers=headers).status_code == 409
    monkeypatch.setattr(get_settings(), "signing_secret", "")
    assert client.get(
        f"/v1/jobs/{job_id}/download-url", headers=headers
    ).status_code == 409


def test_non_download_endpoints_require_api_key(client: TestClient, monkeypatch):
    _secure_settings(monkeypatch)
    job_id = client.post(
        "/v1/jobs", json={"script": SCRIPT}, headers={"X-API-Key": "api-secret"}
    ).json()["job_id"]
    assert client.post("/v1/jobs", json={"script": SCRIPT}).status_code == 401
    assert client.get(f"/v1/jobs/{job_id}").status_code == 401
    assert client.get(f"/v1/jobs/{job_id}/events").status_code == 401
    assert client.get(f"/v1/jobs/{job_id}/stages").status_code == 401
    assert client.post(f"/v1/jobs/{job_id}/cancel").status_code == 401
    assert client.post(f"/v1/jobs/{job_id}/retry").status_code == 401
    assert client.get(f"/v1/jobs/{job_id}/result").status_code == 401


def test_open_mode_allows_video_without_auth(client: TestClient, completed_job: str):
    assert client.get(f"/v1/jobs/{completed_job}/video").status_code == 200
