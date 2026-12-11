"""The mix limiter must actually cap output: auto-level make-up gain must not
push peaks back to full scale after loudness normalisation."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from engine.audio.mix import (
    LIMITER_GUARD,
    LOUDNESS_FILTER,
    MixInput,
    mix_audio,
)
from engine.rendering.ffmpeg import _tool_paths


@pytest.fixture(scope="module")
def loud_tone(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("loud")
    path = tmp / "loud_tone.wav"
    ffmpeg, _ = _tool_paths()
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=48000",
            "-af", "volume=0.98,aformat=channel_layouts=stereo",
            str(path),
        ],
        capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    return path


def _peak_dbfs(path: Path) -> float:
    ffmpeg, _ = _tool_paths()
    result = subprocess.run(
        [ffmpeg, "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, timeout=900,
    )
    match = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", result.stderr)
    assert match, result.stderr[-2000:]
    return float(match.group(1))


def test_limiter_guard_present_in_filter_chain() -> None:
    assert "alimiter=limit=0.891:level=disabled" in LIMITER_GUARD
    assert "loudnorm" in LOUDNESS_FILTER


def test_mix_peaks_stay_under_ceiling(loud_tone: Path, tmp_path: Path) -> None:
    output = tmp_path / "mix.wav"
    probed = mix_audio([MixInput(file=loud_tone, start_seconds=0.0)], None, output)
    assert output.exists()
    assert probed["duration_seconds"] == pytest.approx(2.0, abs=0.2)
    peak = _peak_dbfs(output)
    assert peak <= -0.9, f"mix peaked at {peak} dBFS; limiter ceiling defeated"


def test_mix_with_music_peaks_stay_under_ceiling(
    loud_tone: Path, tmp_path: Path
) -> None:
    output = tmp_path / "mix_music.wav"
    mix_audio(
        [MixInput(file=loud_tone, start_seconds=0.5)],
        loud_tone,
        output,
        music_volume=0.35,
    )
    peak = _peak_dbfs(output)
    assert peak <= -0.9, f"mix peaked at {peak} dBFS; limiter ceiling defeated"


def test_mix_output_is_valid_audio(loud_tone: Path, tmp_path: Path) -> None:
    output = tmp_path / "mix_valid.wav"
    probed = mix_audio([MixInput(file=loud_tone, start_seconds=0.0)], loud_tone, output)
    assert probed["audio_codec"] in {"pcm_s16le", "pcm_f32le", "pcm_s24le"}
    assert probed["duration_seconds"] >= 1.5
