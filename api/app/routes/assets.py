from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.app.dependencies.auth import require_api_key
from engine.database.repositories import AssetRepository

router = APIRouter(dependencies=[Depends(require_api_key)])


@router.get("/assets")
def list_assets(limit: int = 50, offset: int = 0):
    repo = AssetRepository()
    return [asset.to_dict() for asset in repo.list(limit=min(limit, 200), offset=offset)]


@router.get("/assets/{asset_id}")
def get_asset(asset_id: str):
    asset = AssetRepository().get(asset_id)
    if asset is None:
        raise HTTPException(404, "Asset not found")
    return asset.to_dict()
