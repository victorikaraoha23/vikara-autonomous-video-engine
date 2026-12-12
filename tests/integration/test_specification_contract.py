from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_client


@pytest.fixture()
def client() -> TestClient:
    return make_client()


def valid_spec() -> dict:
    return {
        "title": "Phone notification",
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "scenes": [
            {
                "type": "character_scene",
                "scene_id": "scene_001",
                "duration_seconds": 4,
                "character": {"style": "stickman", "action": "reaching"},
            }
        ],
    }


def test_capabilities_describe_live_scene_contract(client: TestClient) -> None:
    response = client.get("/v1/capabilities")
    assert response.status_code == 200
    body = response.json()
    assert body["contract"]["version"] == "1"
    assert "character_scene" in {scene["type"] for scene in body["scene_types"]}
    assert "reaching" in body["characters"]["actions"]
    assert body["execution"]["arbitrary_source_execution"] is False


def test_specification_validation_returns_normalized_spec(client: TestClient) -> None:
    response = client.post("/v1/specifications/validate", json=valid_spec())
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["summary"]["scene_count"] == 1
    assert body["summary"]["duration_seconds"] == 4
    assert body["summary"]["estimated_frames"] == 120
    assert body["normalized_spec"]["scenes"][0]["type"] == "character_scene"


@pytest.mark.parametrize(
    "mutation",
    [
        {"fps": 48},
        {"width": 1079},
        {"scenes": []},
        {"scenes": [{"type": "character_scene", "scene_id": "scene_001", "duration_seconds": 2, "character": {"action": "teleport"}}]},
    ],
)
def test_specification_validation_rejects_invalid_specs(
    client: TestClient, mutation: dict
) -> None:
    payload = valid_spec()
    payload.update(mutation)
    assert client.post("/v1/specifications/validate", json=payload).status_code == 422


def test_capabilities_and_validation_require_api_key_when_configured(
    client: TestClient,
) -> None:
    from engine.config import get_settings

    settings = get_settings()
    settings.api_key = "phase-one-secret"
    try:
        assert client.get("/v1/capabilities").status_code == 401
        assert client.post(
            "/v1/specifications/validate", json=valid_spec()
        ).status_code == 401
        headers = {"X-API-Key": "phase-one-secret"}
        assert client.get("/v1/capabilities", headers=headers).status_code == 200
        assert client.post(
            "/v1/specifications/validate", json=valid_spec(), headers=headers
        ).status_code == 200
    finally:
        settings.api_key = None
