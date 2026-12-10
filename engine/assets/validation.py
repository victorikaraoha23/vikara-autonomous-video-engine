"""Asset validation: nothing enters the library unvalidated.

Every asset must exist, be within the size budget, and match its declared
type (magic bytes for .blend, ffprobe for images) before it is usable.
"""

from __future__ import annotations

from pathlib import Path

from engine.config import get_settings
from engine.rendering.ffmpeg import probe

BLENDER_MAGIC = b"BLENDER"
MIN_IMAGE_DIMENSION = 16
MAX_IMAGE_DIMENSION = 8192
IMAGE_CODECS = {"png", "mjpeg", "jpeg"}


class AssetValidationError(Exception):
    """The produced asset is missing, oversized, or not what it claims to be."""


def _check_exists_and_size(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise AssetValidationError(f"Asset file missing or empty: {path}")
    max_bytes = get_settings().assets_max_file_bytes
    size = path.stat().st_size
    if size > max_bytes:
        raise AssetValidationError(
            f"Asset file too large: {size} bytes (limit {max_bytes})"
        )


def validate_asset_file(path: Path, asset_type: str) -> dict:
    """Validate one asset file; returns metadata (e.g. width/height for images)."""
    _check_exists_and_size(path)
    if asset_type == "geometry":
        with path.open("rb") as handle:
            if handle.read(len(BLENDER_MAGIC)) != BLENDER_MAGIC:
                raise AssetValidationError(f"Asset is not a valid .blend file: {path}")
        return {}
    if asset_type in ("image", "background"):
        try:
            probed = probe(path)
        except RuntimeError as exc:
            raise AssetValidationError(f"Asset is not a readable image: {path}") from exc
        if probed.video_codec not in IMAGE_CODECS:
            raise AssetValidationError(
                f"Asset is not a still image (codec: {probed.video_codec}): {path}"
            )
        if probed.width is None or probed.height is None:
            raise AssetValidationError(f"Asset has no dimensions: {path}")
        if not (MIN_IMAGE_DIMENSION <= probed.width <= MAX_IMAGE_DIMENSION):
            raise AssetValidationError(f"Asset width out of range: {probed.width}")
        if not (MIN_IMAGE_DIMENSION <= probed.height <= MAX_IMAGE_DIMENSION):
            raise AssetValidationError(f"Asset height out of range: {probed.height}")
        return {"width": probed.width, "height": probed.height}
    raise AssetValidationError(f"Unknown asset type: {asset_type}")
