from fastapi.testclient import TestClient

from openmontage.api import app

client = TestClient(app)


def test_health_is_public():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_job_endpoint_requires_auth():
    response = client.post("/v1/jobs", json={})
    assert response.status_code in (401, 503)


def test_job_id_path_traversal_is_rejected(monkeypatch):
    monkeypatch.setenv("OPENMONTAGE_API_TOKEN", "x" * 40)
    response = client.get("/v1/jobs/..%2F..%2Fetc%2Fpasswd",
                           headers={"Authorization": f"Bearer {'x' * 40}"})
    assert response.status_code == 404
