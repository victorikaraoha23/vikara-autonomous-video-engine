"""Reusable asset library: resolve asset requests with dedupe and validation.

Resolution order per request:
1. Registry lookup by input hash — an already-validated asset is reused, so a
   retried job never pays twice for the same expensive generation.
2. Generate/procedurally build via the matching strategy.
3. Validate; only validated files enter the library.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path

from engine.assets import procedural
from engine.assets.imagegen import ImageProvider, ImageProviderConfigError
from engine.assets.registry import AssetRequest
from engine.assets.validation import AssetValidationError, validate_asset_file
from engine.config import get_settings
from engine.database.models import Asset
from engine.database.repositories import AssetRepository
from engine.orchestration.retry import PermanentJobError

logger = logging.getLogger(__name__)


class AssetCapabilityError(PermanentJobError):
    """The asset cannot be produced with the configured providers (permanent)."""


class AssetError(Exception):
    """Transient asset production failure (generator/provider broke)."""


EXTENSIONS = {"geometry": ".blend", "background": ".png", "image": ".png"}


class AssetLibrary:
    def __init__(self, image_provider: ImageProvider | None = None, settings=None) -> None:
        self.settings = settings or get_settings()
        self.image_provider = image_provider
        self.repo = AssetRepository()

    def resolve(self, request: AssetRequest, job_id: str | None = None) -> Asset:
        existing = self.repo.get_by_input_hash(request.input_hash)
        if existing is not None and existing.status == "validated":
            if Path(existing.file).exists():
                self._attach_scenes(existing, request.scene_ids)
                logger.info(
                    "Reusing library asset",
                    extra={"extra": {"asset_id": existing.asset_id}},
                )
                return self.repo.get(existing.asset_id)
            self.repo.update(existing.asset_id, status="rejected", error="library file disappeared")
        return self._produce(request, job_id)

    def _produce(self, request: AssetRequest, job_id: str | None) -> Asset:
        asset_id = f"asset_{uuid.uuid4().hex[:12]}"
        library_dir = Path(self.settings.assets_dir) / asset_id[:8]
        output = library_dir / f"{asset_id}{EXTENSIONS[request.type]}"
        record = self.repo.create(
            Asset(
                asset_id=asset_id,
                type=request.type,
                source=self._source_for(request.type),
                file=str(output),
                scene_ids=request.scene_ids,
                status="pending",
                input_hash=request.input_hash,
                origin_job_id=job_id,
            )
        )
        try:
            self._generate(request, output)
            info = validate_asset_file(output, request.type)
        except AssetValidationError as exc:
            self.repo.update(asset_id, status="rejected", error=str(exc))
            raise
        except (ImageProviderConfigError,) as exc:
            self.repo.update(asset_id, status="rejected", error=str(exc))
            raise AssetCapabilityError(str(exc)) from exc
        except Exception as exc:
            self.repo.update(asset_id, status="rejected", error=str(exc))
            raise AssetError(f"Asset production failed for {asset_id}: {exc}") from exc
        return self.repo.update(
            asset_id,
            status="validated",
            sha256=_sha256(output),
            width=info.get("width"),
            height=info.get("height"),
        )

    def _generate(self, request: AssetRequest, output: Path) -> None:
        if request.type == "geometry":
            key = {
                "asset_id": output.stem,
                "geometry": request.key["geometry"],
                "color": request.key["color"],
                "scale": request.key["scale"],
            }
            procedural.build_blender_geometry(key, output)
        elif request.type == "background":
            procedural.build_gradient_background(request.key, output)
        elif request.type == "image":
            if self.image_provider is None:
                raise ImageProviderConfigError(
                    "No image provider configured; set VIKARA_IMAGEGEN_PROVIDER"
                )
            generated = self.image_provider.generate(request.prompt or "abstract texture")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(generated.data)
        else:
            raise AssetCapabilityError(f"Unknown asset type: {request.type}")

    def _source_for(self, asset_type: str) -> str:
        return {
            "geometry": "procedural_blender",
            "background": "procedural_ffmpeg",
            "image": "generated_image",
        }[asset_type]

    def _attach_scenes(self, asset: Asset, scene_ids: list[str]) -> None:
        merged = sorted(set(asset.scene_ids or []) | set(scene_ids))
        if merged != (asset.scene_ids or []):
            self.repo.update(asset.asset_id, scene_ids=merged)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
