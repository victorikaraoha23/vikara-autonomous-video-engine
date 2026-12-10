"""Procedural music beds: deterministic, licensed-by-construction audio.

A quiet ambient pad built from ffmpeg sine layers — an original generated
asset with full provenance, no third-party samples.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from engine.rendering.ffmpeg import _tool_paths

logger = logging.getLogger(__name__)

CHORD_FREQUENCIES = (110.0, 164.81, 220.0)


def build_music_bed(duration_seconds: float, output: Path, volume: float = 0.35) -> Path:
    """Render a quiet ambient pad of exactly the requested duration."""
    if duration_seconds <= 0:
        raise ValueError("Music bed duration must be positive")
    ffmpeg, _ = _tool_paths()
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = f"{duration_seconds:.3f}"
    fade_out_start = max(0.0, duration_seconds - 1.0)
    inputs: list[str] = []
    for frequency in CHORD_FREQUENCIES:
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={duration}"]
    filters = (
        f"[0:a][1:a][2:a]amix=inputs=3:normalize=1,"
        f"tremolo=f=0.3:d=0.3,volume={volume:.3f},"
        f"afade=t=in:st=0:d=1,afade=t=out:st={fade_out_start:.3f}:d=1,"
        "aformat=sample_rates=48000:channel_layouts=stereo"
    )
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            *inputs,
            "-filter_complex", filters,
            str(output),
        ],
        capture_output=True, text=True, timeout=600,
    )
    if result.returncode != 0 or not output.exists():
        raise RuntimeError(f"Music bed generation failed: {result.stderr[-3000:]}")
    return output
