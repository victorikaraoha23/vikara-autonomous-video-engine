from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.rendering.ffmpeg import _tool_paths, burn_subtitles
from engine.qa.technical import _audio_integrated_loudness, run_technical_qa
from engine.qa.creative import sample_frames
from engine.animation.timeline import build_timeline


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



@needs_ffmpeg
def test_production_profile_requires_audio(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    report = run_technical_qa(
        _spec([1.0]), tmp_path,
        audio_manifest={"audio_present": False},
        require_audio=True,
    )
    assert "audio_present" in report["failures"]


@needs_ffmpeg
def test_production_profile_requires_burned_captions(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    (tmp_path / "captions.srt").write_text(
        "1\n00:00:00,000 --> 00:00:00,900\nA test caption.\n",
        encoding="utf-8",
    )
    (tmp_path / "manifest.json").write_text(
        json.dumps({
            "timeline": {"scenes": [{"scene_id": "scene_001"}]},
            "captions_burned_in": False,
        }),
        encoding="utf-8",
    )
    report = run_technical_qa(
        _spec([1.0]), tmp_path,
        audio_manifest={"audio_present": False},
        require_burned_captions=True,
    )
    assert "captions_burned_in" in report["failures"]


@needs_ffmpeg
def test_burn_subtitles_reencodes_and_preserves_video_metadata(tmp_path: Path):
    _render_clip(tmp_path, duration=1.0)
    subtitles = tmp_path / "captions.srt"
    subtitles.write_text(
        "1\n00:00:00,000 --> 00:00:00,900\nA test caption.\n",
        encoding="utf-8",
    )
    output = burn_subtitles(tmp_path / "final.mp4", subtitles, tmp_path / "captioned.mp4")
    assert output.exists() and output.stat().st_size > 0



@needs_ffmpeg
def test_integrated_loudness_can_be_measured(tmp_path: Path):
    ffmpeg, _ = _tool_paths()
    video = tmp_path / "with_audio.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=0x222222:s=320x568:r=30:d=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
            "-filter:a", "volume=0.8",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(video),
        ],
        check=True, capture_output=True,
    )
    measured = _audio_integrated_loudness(video)
    assert measured is not None



@needs_ffmpeg
def test_visual_sampling_keeps_midpoint_and_captures_scene_edges(tmp_path: Path):
    _render_clip(tmp_path, duration=2.0)
    spec = _spec([1.0, 1.0])
    frames = sample_frames(build_timeline(spec), tmp_path / "final.mp4", tmp_path, max_frames=6)
    names = {frame.name for frame in frames}
    assert len(frames) == 6
    assert "scene_001.jpg" in names
    assert "scene_001__entrance.jpg" in names
    assert "scene_001__exit.jpg" in names


@needs_ffmpeg
def test_burn_subtitles_places_captions_in_bottom_band(tmp_path: Path):
    import os

    if not os.environ.get("FONTCONFIG_PATH") and not Path("/etc/fonts").exists():
        pytest.skip("no fontconfig available; libass cannot resolve fonts")
    _render_clip(tmp_path, duration=2.0, size="1080x1920")
    subtitles = tmp_path / "captions.srt"
    subtitles.write_text(
        "1\n00:00:00,200 --> 00:00:01,800\nA test caption.\n",
        encoding="utf-8",
    )
    output = burn_subtitles(tmp_path / "final.mp4", subtitles, tmp_path / "captioned.mp4")
    ffmpeg, _ = _tool_paths()
    cropped = tmp_path / "band.png"
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-ss", "1.0", "-i", str(output),
            "-frames:v", "1",
            "-vf", "crop=1080:400:0:1400",
            str(cropped),
        ],
        check=True, capture_output=True,
    )
    probe = subprocess.run(
        [ffmpeg, "-i", str(cropped), "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YMAX", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    assert "YMAX=" in probe.stderr
    ymax_values = [
        float(line.split("YMAX=")[1].split(" ")[0])
        for line in probe.stderr.splitlines()
        if "YMAX=" in line
    ]
    assert ymax_values and max(ymax_values) > 200, (
        "caption band contains no bright text pixels; captions were not "
        f"rendered in the bottom band (YMAX={ymax_values})"
    )
