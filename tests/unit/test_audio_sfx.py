from __future__ import annotations

import pytest

from engine.audio.sfx import build_sound_effect
from engine.rendering.ffmpeg import _tool_paths, probe_audio


def _ffmpeg_ready() -> bool:
    try:
        _tool_paths()
        return True
    except Exception:
        return False


needs_ffmpeg = pytest.mark.skipif(not _ffmpeg_ready(), reason="ffmpeg/ffprobe not available")


@pytest.mark.parametrize("event", ["whoosh", "tick", "impact", "boing", "pop", "ding"])
@needs_ffmpeg
def test_builds_valid_original_sound_effect(event, tmp_path):
    result = build_sound_effect(event, tmp_path / f"{event}.wav")
    assert result["status"] == "validated"
    assert result["source"] == "procedural_ffmpeg"
    assert probe_audio(tmp_path / f"{event}.wav")["duration_seconds"] > 0


def test_unknown_sound_effect_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="Unsupported sound effect"):
        build_sound_effect("random", tmp_path / "random.wav")
