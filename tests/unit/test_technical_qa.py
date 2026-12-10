from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.rendering.ffmpeg import _tool_paths
from engine.qa.technical import run_technical_qa


def _ffmpeg_ready() -> bool:
    try:
        _tool_paths()
        return True
    except Exception:
        return False


needs_ffmpeg = pytest.mark.skipif(not _ffmpeg_ready(), reason="ffmpeg/ffprobe not available")


def _spec(durations: list[float], width: int = 320, height: int = 568) -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "t",
            "width": width,
            "height": height,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": f"scene_{i + 1:03d}",
                    "duration_seconds": d,
                    "title": f"Scene {i}",
                    "background": "gradient",
                }
                for i, d in enumerate(durations)
            ],
        }
    )


def _render_clip(output_dir: Path, *, color: str = "0xdf1377", duration: float = 1.0,
                 size: str = "320x568") -> Path:
    ffmpeg, _ = _tool_paths()
    output_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=30:d={duration:.2f}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(output_dir / "final.mp4"),
        ],
        check=True, capture_output=True,
    )
    return output_dir / "final.mp4"


@needs_ffmpeg
def test_passes_on_matching_output(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    report = run_technical_qa(_spec([1.0]), tmp_path)
    assert report["passed"] is True, report["failures"]
    names = {c["name"] for c in report["checks"]}
    assert {"file_integrity", "duration", "resolution", "frame_rate", "encoding"} <= names


@needs_ffmpeg
def test_duration_mismatch_fails(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    report = run_technical_qa(_spec([4.0]), tmp_path)
    assert report["passed"] is False
    assert "duration" in report["failures"]


@needs_ffmpeg
def test_resolution_mismatch_fails(tmp_path: Path):
    _render_clip(tmp_path, size="640x360")
    report = run_technical_qa(_spec([1.0], width=640, height=360), tmp_path)
    report2 = run_technical_qa(_spec([1.0]), tmp_path)
    assert report2["passed"] is False
    assert "resolution" in report2["failures"]


@needs_ffmpeg
def test_missing_file_fails(tmp_path: Path):
    report = run_technical_qa(_spec([1.0]), tmp_path)
    assert report["passed"] is False
    assert "file_integrity" in report["failures"]


@needs_ffmpeg
def test_expected_audio_missing_fails(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    report = run_technical_qa(
        _spec([1.0]), tmp_path, audio_manifest={"audio_present": True}
    )
    assert "audio_present" in report["failures"]


@needs_ffmpeg
def test_audio_not_required_passes(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    report = run_technical_qa(_spec([1.0]), tmp_path, audio_manifest={"audio_present": False})
    assert report["passed"] is True, report["failures"]


@needs_ffmpeg
def test_missing_asset_file_fails(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    manifest_path = tmp_path / "assets" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps({"assets": [
        {"file": str(tmp_path / "assets" / "gone.blend"), "status": "validated"},
    ]}))
    report = run_technical_qa(_spec([1.0]), tmp_path)
    assert "missing_assets" in report["failures"]


@needs_ffmpeg
def test_black_frames_warn_not_fail(tmp_path: Path):
    _render_clip(tmp_path, color="0x000000", duration=1.0)
    report = run_technical_qa(_spec([1.0]), tmp_path)
    black = next(c for c in report["checks"] if c["name"] == "black_frames")
    assert black["status"] == "warn"
    assert report["passed"] is True
