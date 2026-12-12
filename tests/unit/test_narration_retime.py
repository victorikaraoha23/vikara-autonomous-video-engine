"""Tests for narration-driven scene retiming (dead-air removal)."""

from pathlib import Path

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.audio.sync import retime_spec_to_narration
from engine.rendering.ffmpeg import _tool_paths

PLAN_PATH = Path(__file__).resolve().parents[2] / "examples" / "pilot_ancient_childhood.plan.json"


def _make_tone_mp3(path: Path, seconds: float) -> None:
    ffmpeg, _ = _tool_paths()
    import subprocess

    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:a", "libmp3lame", str(path),
        ],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.fixture()
def spec() -> VideoSpec:
    plan = pytest.importorskip("json").loads(PLAN_PATH.read_text(encoding="utf-8"))
    return VideoSpec.model_validate(plan["spec"])


def test_retime_shrinks_scenes_to_narration(spec: VideoSpec, tmp_path: Path):
    narration_dir = tmp_path / "narration"
    narration_dir.mkdir()
    _make_tone_mp3(narration_dir / "scene_001.mp3", 5.0)
    _make_tone_mp3(narration_dir / "scene_002.mp3", 3.0)

    retimed = retime_spec_to_narration(spec, narration_dir)

    assert retimed is not None
    durations = {s.scene_id: s.duration_seconds for s in retimed.scenes}
    assert durations["scene_001"] == pytest.approx(5.6, abs=0.05)
    assert durations["scene_002"] == pytest.approx(3.6, abs=0.05)
    assert durations["scene_001"] < 8.0
    untouched = {s.scene_id: s.duration_seconds for s in retimed.scenes}["scene_003"]
    assert untouched == 8.0
    assert sum(s.duration_seconds for s in retimed.scenes) < sum(
        s.duration_seconds for s in spec.scenes
    )


def test_retime_returns_none_when_all_scenes_fit(spec: VideoSpec, tmp_path: Path):
    narration_dir = tmp_path / "narration"
    narration_dir.mkdir()
    _make_tone_mp3(narration_dir / "scene_001.mp3", 8.0)

    assert retime_spec_to_narration(spec, narration_dir) is None


def test_retime_respects_minimum_scene_length(spec: VideoSpec, tmp_path: Path):
    narration_dir = tmp_path / "narration"
    narration_dir.mkdir()
    _make_tone_mp3(narration_dir / "scene_001.mp3", 0.5)

    retimed = retime_spec_to_narration(spec, narration_dir)

    assert retimed is not None
    durations = {s.scene_id: s.duration_seconds for s in retimed.scenes}
    assert durations["scene_001"] == pytest.approx(2.5, abs=0.05)
