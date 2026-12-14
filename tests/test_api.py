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
