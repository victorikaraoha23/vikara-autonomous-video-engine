"""Asset request types and manifest shapes for the asset library."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, Field

AssetType = Literal["geometry", "background", "image"]
AssetSource = Literal["procedural_blender", "procedural_ffmpeg", "generated_image", "library"]
AssetStatus = Literal["pending", "validated", "rejected"]

GEOMETRY_TYPES = ("torus_knot", "icosphere", "cube", "cylinder")
BACKGROUND_STYLES = ("dark", "light", "gradient")


def input_hash_for(asset_type: str, key: dict[str, Any]) -> str:
    """Stable dedupe hash: identical inputs always map to one library asset."""
    canonical = json.dumps({"type": asset_type, "key": key}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AssetRequest(BaseModel):
    """One asset a scene needs; `key` holds the generator inputs."""

    type: AssetType
    key: dict[str, Any]
    scene_ids: list[str] = Field(default_factory=list)
    prompt: str | None = Field(default=None, max_length=2000)

    @property
    def input_hash(self) -> str:
        return input_hash_for(self.type, self.key)


def manifest_entry(asset) -> dict[str, Any]:
    """Blueprint asset-manifest shape with provenance."""
    return {
        "asset_id": asset.asset_id,
        "type": asset.type,
        "source": asset.source,
        "file": asset.file,
        "license": asset.license,
        "scene_ids": asset.scene_ids,
        "status": asset.status,
    }
