from __future__ import annotations

from pathlib import Path

import pytest

from engine.assets.validation import AssetValidationError, validate_asset_file
from engine.rendering.ffmpeg import _tool_paths


def _ffmpeg_ready() -> bool:
    try:
        _tool_paths()
        return True
    except Exception:
        return False


needs_ffmpeg = pytest.mark.skipif(not _ffmpeg_ready(), reason="ffmpeg/ffprobe not available")


def test_missing_file_rejected(tmp_path: Path):
    with pytest.raises(AssetValidationError, match="missing or empty"):
        validate_asset_file(tmp_path / "nope.blend", "geometry")


def test_empty_file_rejected(tmp_path: Path):
    target = tmp_path / "empty.blend"
    target.write_bytes(b"")
    with pytest.raises(AssetValidationError, match="missing or empty"):
        validate_asset_file(target, "geometry")


def test_oversized_file_rejected(tmp_path: Path, monkeypatch):
    from engine.config import get_settings

    target = tmp_path / "big.blend"
    target.write_bytes(b"BLENDER" + b"x" * 2048)
    monkeypatch.setattr(get_settings(), "assets_max_file_bytes", 1024)
    with pytest.raises(AssetValidationError, match="too large"):
        validate_asset_file(target, "geometry")


def test_geometry_magic_bytes(tmp_path: Path):
    good = tmp_path / "good.blend"
    good.write_bytes(b"BLENDER" + b"\x00" * 64)
    assert validate_asset_file(good, "geometry") == {}
    bad = tmp_path / "bad.blend"
    bad.write_bytes(b"not-a-blend-file" + b"\x00" * 64)
    with pytest.raises(AssetValidationError, match="not a valid .blend"):
        validate_asset_file(bad, "geometry")


def test_unknown_type_rejected(tmp_path: Path):
    target = tmp_path / "mystery.bin"
    target.write_bytes(b"data")
    with pytest.raises(AssetValidationError, match="Unknown asset type"):
        validate_asset_file(target, "texture3d")


@needs_ffmpeg
def test_valid_image_passes_with_dimensions(tmp_path: Path):
    import subprocess

    from engine.rendering.ffmpeg import _tool_paths

    ffmpeg, _ = _tool_paths()
    target = tmp_path / "bg.png"
    subprocess.run(
        [ffmpeg, "-y", "-f", "lavfi", "-i", "gradients=s=320x568", "-frames:v", "1", str(target)],
        check=True, capture_output=True,
    )
    info = validate_asset_file(target, "background")
    assert (info["width"], info["height"]) == (320, 568)


@needs_ffmpeg
def test_corrupt_image_rejected(tmp_path: Path):
    target = tmp_path / "broken.png"
    target.write_bytes(b"\x89PNG\r\n\x1a\n" + b"garbage")
    with pytest.raises(AssetValidationError):
        validate_asset_file(target, "image")
