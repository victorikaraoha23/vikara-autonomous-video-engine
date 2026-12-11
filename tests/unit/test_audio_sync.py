"""Narration sync-fit tests (real ffmpeg, short synthetic audio)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from engine.audio.sync import MAX_TEMPO, fit_segment_to_scene
from engine.rendering.ffmpeg import _tool_paths, probe_audio


def _synth_mp3(path: Path, seconds: float) -> None:
    ffmpeg, _ = _tool_paths()
    subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:a", "libmp3lame", "-q:a", "5", str(path),
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def ffmpeg_available():
    try:
        _tool_paths()
    except RuntimeError:
        pytest.skip("ffmpeg unavailable")


def test_overrunning_segment_is_fitted(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 3.0)
    result = fit_segment_to_scene(target, 2.0)
    assert result["fitted"] is True
    assert result["tempo"] > 1.0
    assert result["tempo"] <= MAX_TEMPO
    assert result["fitted_duration_seconds"] < result["original_duration_seconds"]
    probed = probe_audio(target)
    assert probed["duration_seconds"] == pytest.approx(
        result["fitted_duration_seconds"], abs=0.1
    )


def test_fitting_is_idempotent(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 3.0)
    first = fit_segment_to_scene(target, 2.0)
    second = fit_segment_to_scene(target, 2.0)
    assert first["fitted"] is True
    assert second["already_fitted"] is True
    assert second["fitted"] is False
    assert second["tempo"] == 1.0
    assert second["fitted_duration_seconds"] == pytest.approx(
        first["fitted_duration_seconds"], abs=0.1
    )
    assert not target.with_name("scene_001.fitted.mp3").exists()


def test_segment_within_budget_is_untouched(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 1.5)
    result = fit_segment_to_scene(target, 4.0)
    assert result["fitted"] is False
    assert result["tempo"] == 1.0


def test_tiny_scene_budget_is_never_fitted(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 3.0)
    result = fit_segment_to_scene(target, 0.4)
    assert result["fitted"] is False


def test_lead_in_reduces_the_budget(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 2.0)
    relaxed = fit_segment_to_scene(target, 2.5, lead_in=0.0)
    _synth_mp3(target, 2.0)
    tight = fit_segment_to_scene(target, 2.5, lead_in=0.4)
    assert relaxed["fitted"] is False
    assert tight["fitted"] is True
