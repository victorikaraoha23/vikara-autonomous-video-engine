"""Narration sync-fit tests (real ffmpeg, short synthetic audio)."""

from __future__ import annotations

import hashlib
import json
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
    _synth_mp3(target, 2.2)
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
    _synth_mp3(target, 2.4)
    first = fit_segment_to_scene(target, 2.0)
    second = fit_segment_to_scene(target, 2.0)
    assert first["fitted"] is True
    assert second["already_fitted"] is True
    assert second["fitted"] is False
    assert second["tempo"] == first["tempo"]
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


def test_fitted_audio_is_backed_up_and_sidecar_tracks_params(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 2.4)
    result = fit_segment_to_scene(target, 2.0)
    assert result["fitted"] is True
    backup = target.with_name("scene_001.source.mp3")
    assert backup.exists()
    assert result["source_backed_up"] is True
    sidecar = json.loads(target.with_name("scene_001.sync.json").read_text())
    assert sidecar["version"] == 2
    assert sidecar["scene_duration_seconds"] == 2.0
    assert sidecar["lead_in_seconds"] == 0.0
    assert sidecar["source_sha256"]


def test_changed_scene_duration_refits_from_preserved_source(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 2.4)
    first = fit_segment_to_scene(target, 2.2)
    second = fit_segment_to_scene(target, 2.05)
    assert first["fitted"] is True
    assert second["fitted"] is True
    assert second["already_fitted"] is False
    assert second["tempo"] > first["tempo"]
    probed = probe_audio(target)
    assert probed["duration_seconds"] == pytest.approx(
        second["fitted_duration_seconds"], abs=0.1
    )


def test_shortened_scene_beyond_fitted_audio_reports_overrun(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 3.0)
    fit_segment_to_scene(target, 2.6)
    tightened = fit_segment_to_scene(target, 2.0)
    assert tightened["still_overruns"] is True
    assert tightened["error"] is not None
    assert "lengthen the scene" in tightened["error"]


def test_tempo_ceiling_exhaustion_fails_instead_of_overrunning(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 4.0)
    result = fit_segment_to_scene(target, 2.2)
    assert result["still_overruns"] is True
    assert result["fitted"] is False
    assert result["required_tempo"] > MAX_TEMPO
    assert result["error"] is not None


def test_changed_source_audio_invalidates_the_cache(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 2.4)
    first = fit_segment_to_scene(target, 2.0)
    backup = target.with_name("scene_001.source.mp3")
    _synth_mp3(backup, 1.2)
    refreshed = fit_segment_to_scene(target, 2.0)
    assert refreshed["already_fitted"] is False
    assert refreshed["source_sha256"] != first["source_sha256"]
    assert refreshed["fitted"] is False


def test_repeated_fitting_never_touches_the_fitted_file(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 2.4)
    fit_segment_to_scene(target, 2.0)
    digest_before = hashlib.sha256(target.read_bytes()).hexdigest()
    for _ in range(3):
        again = fit_segment_to_scene(target, 2.0)
        assert again["already_fitted"] is True
        assert again["fitted"] is False
    digest_after = hashlib.sha256(target.read_bytes()).hexdigest()
    assert digest_before == digest_after


def test_corrupt_sidecar_refits_from_source(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 2.4)
    fit_segment_to_scene(target, 2.0)
    target.with_name("scene_001.sync.json").write_text("{not json", encoding="utf-8")
    result = fit_segment_to_scene(target, 2.0)
    assert result["fitted"] is True
    assert result["already_fitted"] is False
    sidecar = json.loads(target.with_name("scene_001.sync.json").read_text())
    assert sidecar["version"] == 2


def test_tiny_budget_is_reported_not_fitted(tmp_path: Path, ffmpeg_available):
    target = tmp_path / "scene_001.mp3"
    _synth_mp3(target, 3.0)
    result = fit_segment_to_scene(target, 0.4)
    assert result["error"] is not None
    assert result["fitted"] is False
