"""Audio mixing: narration over a ducked music bed, limiter-guarded.

The mix places each narration segment at its timeline offset, ducks the music
under speech via sidechain compression, and hard-limits the result to prevent
clipping.
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from engine.rendering.ffmpeg import _tool_paths, probe_audio

logger = logging.getLogger(__name__)

LIMIT_CEILING = "0.891"
LIMITER_GUARD = f"alimiter=limit={LIMIT_CEILING}:level=disabled"
LOUDNESS_FILTER = "loudnorm=I=-16:TP=-1.0:LRA=11"


@dataclass
class MixInput:
    file: Path
    start_seconds: float
    kind: str = "narration"


def mix_audio(
    narration: list[MixInput],
    music_path: Path | None,
    output: Path,
    music_volume: float = 0.35,
) -> dict:
    """Mix narration segments (and optional music) into one WAV file."""
    ffmpeg, _ = _tool_paths()
    output.parent.mkdir(parents=True, exist_ok=True)
    inputs: list[str] = []
    filters = ""
    labels: list[str] = []

    if music_path is not None:
        inputs += ["-i", str(music_path)]
    for index, item in enumerate(narration, start=music_path is not None):
        inputs += ["-i", str(item.file)]
        delay_ms = int(round(item.start_seconds * 1000))
        filters += (
            f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"adelay={delay_ms}:all=1[nar{index}];"
        )
        labels.append(f"[nar{index}]")

    if music_path is not None and narration:
        music_duration = probe_audio(music_path)["duration_seconds"]
        music_index = 0
        filters += (
            f"[{music_index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={music_volume:.3f}[mus];"
        )
        narration_mix = "".join(labels)
        filters += (
            f"{narration_mix}amix=inputs={len(labels)}:normalize=0,"
            f"apad=whole_dur={music_duration:.3f},asplit=2[voice_sidechain][voice_mix];"
        )
        filters += (
            f"[mus][voice_sidechain]sidechaincompress=threshold=0.02:ratio=6:"
            f"attack=20:release=400[duck];"
        )
        filters += f"[duck][voice_mix]amix=inputs=2:duration=first:normalize=0,{LOUDNESS_FILTER},{LIMITER_GUARD}[out]"
    elif narration:
        narration_mix = "".join(labels)
        filters += (
            f"{narration_mix}amix=inputs={len(labels)}:normalize=0,"
            f"{LOUDNESS_FILTER},{LIMITER_GUARD}[out]"
        )
    elif music_path is not None:
        filters += (
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={music_volume:.3f},{LOUDNESS_FILTER},{LIMITER_GUARD}[out]"
        )
    else:
        raise ValueError("Nothing to mix: provide narration, music, or both")

    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            *inputs,
            "-filter_complex", filters,
            "-map", "[out]",
            str(output),
        ],
        capture_output=True, text=True, timeout=1800,
    )
    if result.returncode != 0 or not output.exists():
        raise RuntimeError(f"Audio mix failed: {result.stderr[-3000:]}")
    probed = probe_audio(output)
    logger.info(
        "Audio mixed",
        extra={"extra": {"output": str(output), "duration": probed["duration_seconds"]}},
    )
    return probed
