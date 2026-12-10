from __future__ import annotations

from tests.conftest import reset_database

from engine.assets.registry import AssetRequest, input_hash_for
from engine.database.models import Asset
from engine.database.repositories import AssetRepository
from engine.database.session import create_all, get_engine


def _asset(asset_id: str, input_hash: str, status: str = "validated") -> Asset:
    return Asset(
        asset_id=asset_id,
        type="geometry",
        source="procedural_blender",
        file=f"/assets/{asset_id}.blend",
        scene_ids=["scene_001"],
        status=status,
        input_hash=input_hash,
    )


def setup_function():
    reset_database()
    create_all(get_engine())


def test_create_and_get_roundtrip():
    repo = AssetRepository()
    repo.create(_asset("asset_aaa", "hash1"))
    fetched = repo.get("asset_aaa")
    assert fetched is not None
    assert fetched.type == "geometry"
    assert fetched.license == "original_generated_asset"
    assert fetched.scene_ids == ["scene_001"]


def test_get_by_input_hash_prefers_validated():
    repo = AssetRepository()
    repo.create(_asset("asset_rej", "hashX", status="rejected"))
    repo.create(_asset("asset_ok", "hashX", status="validated"))
    found = repo.get_by_input_hash("hashX")
    assert found.asset_id == "asset_ok"


def test_get_by_input_hash_falls_back_to_newest():
    repo = AssetRepository()
    repo.create(_asset("asset_old", "hashY", status="rejected"))
    repo.create(_asset("asset_new", "hashY", status="rejected"))
    found = repo.get_by_input_hash("hashY")
    assert found.asset_id == "asset_new"


def test_update_status_and_scene_ids():
    repo = AssetRepository()
    repo.create(_asset("asset_upd", "hashZ", status="pending"))
    updated = repo.update(
        "asset_upd", status="validated", sha256="abc", width=320, height=568
    )
    assert updated.status == "validated"
    assert updated.sha256 == "abc"
    assert (updated.width, updated.height) == (320, 568)


def test_list_returns_newest_first():
    repo = AssetRepository()
    repo.create(_asset("asset_1", "h1"))
    repo.create(_asset("asset_2", "h2"))
    listed = repo.list()
    assert [a.asset_id for a in listed] == ["asset_2", "asset_1"]


def test_input_hash_is_stable_and_order_insensitive():
    first = input_hash_for("geometry", {"geometry": "cube", "color": "#101010", "scale": 1.0})
    second = input_hash_for("geometry", {"scale": 1.0, "color": "#101010", "geometry": "cube"})
    other = input_hash_for("geometry", {"geometry": "cube", "color": "#101011", "scale": 1.0})
    assert first == second
    assert first != other


def test_asset_request_hash_property():
    request = AssetRequest(type="geometry", key={"geometry": "cube", "color": "#101010", "scale": 1.0})
    assert request.input_hash == input_hash_for("geometry", request.key)
    assert AssetRequest(type="geometry", key=request.key, scene_ids=["scene_002"]).input_hash == request.input_hash
