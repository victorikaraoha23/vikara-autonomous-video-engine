"""Asset planner: determine what a validated VideoSpec needs, then resolve it.

Every asset the plan references is resolved (from the library or produced)
and validated BEFORE rendering starts, so a missing asset is detected before
any render time is spent.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from engine.animation.scene_spec import VideoSpec
from engine.assets.library import AssetError, AssetLibrary
from engine.assets.registry import AssetRequest, manifest_entry
from engine.creative.brand import load_brand

logger = logging.getLogger(__name__)

ASSET_ATTEMPTS = 3


def collect_requests(spec: VideoSpec) -> list[AssetRequest]:
    """Scan a validated spec for asset needs (deduplicated by input hash)."""
    by_hash: dict[str, AssetRequest] = {}
    palette = load_brand("loop_lore", "1").palette
    for scene in spec.scenes:
        if scene.type == "blender_3d":
            for obj in scene.objects:
                key = {
                    "geometry": obj.geometry,
                    "color": palette.hex_of(obj.color_role),
                    "scale": obj.scale,
                }
                request = AssetRequest(type="geometry", key=key, scene_ids=[scene.scene_id])
                _accumulate(by_hash, request, scene.scene_id)
        elif scene.type == "remotion_typography":
            request = AssetRequest(
                type="background",
                key={"style": scene.background, "width": spec.width, "height": spec.height},
                scene_ids=[scene.scene_id],
            )
            _accumulate(by_hash, request, scene.scene_id)
    return list(by_hash.values())


def _accumulate(by_hash: dict[str, AssetRequest], request: AssetRequest, scene_id: str) -> None:
    existing = by_hash.get(request.input_hash)
    if existing is None:
        by_hash[request.input_hash] = request
    elif scene_id not in existing.scene_ids:
        existing.scene_ids.append(scene_id)


def plan_job_assets(
    spec: VideoSpec,
    job_id: str,
    job_dir: Path,
    library: AssetLibrary | None = None,
) -> dict:
    """Resolve all assets for one job and write the asset manifest."""
    library = library or AssetLibrary()
    requests = collect_requests(spec)
    assets: list[dict] = []
    for request in requests:
        last_error: Exception | None = None
        for attempt in range(1, ASSET_ATTEMPTS + 1):
            try:
                asset = library.resolve(request, job_id=job_id)
                break
            except AssetError as exc:
                last_error = exc
                logger.warning(
                    "Asset production failed; retrying",
                    extra={"extra": {"attempt": attempt, "error": str(exc)[:200]}},
                )
                time.sleep(min(4.0, attempt))
        else:
            raise AssetError(
                f"Asset production failed after {ASSET_ATTEMPTS} attempts: {last_error}"
            )
        fresh = library.repo.get(asset.asset_id)
        assets.append(manifest_entry(fresh or asset))

    manifest = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "assets": assets,
    }
    assets_dir = Path(job_dir) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = assets_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info(
        "Asset plan ready",
        extra={"extra": {"job_id": job_id, "assets": len(assets)}},
    )
    return manifest
