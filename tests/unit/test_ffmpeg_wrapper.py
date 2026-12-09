from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from engine.rendering.ffmpeg import _tool_paths, concat_clips, extract_thumbnail, normalise_clip, probe


def _ffmpeg_available() -> bool:
    try:
        _tool_paths()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None and not _ffmpeg_available(),
    reason="ffmpeg binary not available",
)


def _make_clip(path: Path, seconds: float, size: str, fps: int, colour: str) -> Path:
    ffmpeg, _ = _tool_paths()
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={colour}:s={size}:r={fps}:d={seconds}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
        ],
        check=True,
    )
    return path


def test_probe_reports_metadata(tmp_path: Path):
    clip = _make_clip(tmp_path / "a.mp4", 1.0, "64x64", 30, "red")
    result = probe(clip)
    assert result.width == 64
    assert result.height == 64
    assert result.video_codec == "h264"
    assert not result.has_audio
    assert 0.9 <= result.duration_seconds <= 1.2


def test_probe_rejects_non_media(tmp_path: Path):
    text_file = tmp_path / "not_a_video.mp4"
    text_file.write_text("definitely not an mp4", encoding="utf-8")
    with pytest.raises(RuntimeError):
        probe(text_file)


def test_normalise_resizes_and_pads(tmp_path: Path):
    clip = _make_clip(tmp_path / "raw.mp4", 1.0, "64x64", 30, "blue")
    out = normalise_clip(clip, tmp_path / "norm.mp4", 128, 64, 30)
    result = probe(out)
    assert (result.width, result.height) == (128, 64)
    assert abs(result.duration_seconds - probe(clip).duration_seconds) < 0.2


def test_concat_preserves_total_duration(tmp_path: Path):
    clips = []
    for i, colour in enumerate(("red", "green", "blue")):
        clips.append(_make_clip(tmp_path / f"c{i}.mp4", 1.0, "64x64", 30, colour))
    normalised = [
        normalise_clip(clip, tmp_path / f"n{i}.mp4", 64, 64, 30)
        for i, clip in enumerate(clips)
    ]
    final = concat_clips(normalised, tmp_path / "final.mp4")
    result = probe(final)
    assert 2.7 <= result.duration_seconds <= 3.3


def test_thumbnail_extraction(tmp_path: Path):
    clip = _make_clip(tmp_path / "a.mp4", 2.0, "64x64", 30, "red")
    thumb = extract_thumbnail(clip, tmp_path / "thumb.jpg", at_second=1.0)
    assert thumb.exists() and thumb.stat().st_size > 0
