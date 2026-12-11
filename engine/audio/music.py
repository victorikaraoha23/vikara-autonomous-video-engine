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

MIN_INTENSITY_MULTIPLIER = 0.05
MAX_INTENSITY_MULTIPLIER = 3.0


def _intensity_expression(sections: list[tuple[float, float, float]]) -> str:
    """Build a frame-evaluated volume expression for sorted, non-overlapping sections."""
    ordered = sorted(sections, key=lambda item: (item[0], item[1]))
    previous_end = -1.0
    for start, end, multiplier in ordered:
        if start < previous_end:
            raise ValueError("Intensity sections must not overlap")
        if end <= start:
            raise ValueError("Intensity sections must have positive duration")
        if not MIN_INTENSITY_MULTIPLIER <= multiplier <= MAX_INTENSITY_MULTIPLIER:
            raise ValueError(
                f"Intensity multiplier {multiplier} outside "
                f"[{MIN_INTENSITY_MULTIPLIER}, {MAX_INTENSITY_MULTIPLIER}]"
            )
        previous_end = end
    expression = "1"
    for start, end, multiplier in reversed(ordered):
        expression = (
            f"if(between(t,{start:.3f},{end:.3f}),{multiplier:.3f},{expression})"
        )
    return expression


def build_music_bed(
    duration_seconds: float,
    output: Path,
    volume: float = 0.35,
    intensity_sections: list[tuple[float, float, float]] | None = None,
) -> Path:
    """Render a quiet ambient pad of exactly the requested duration.

    `intensity_sections` are (start_seconds, end_seconds, multiplier) triples
    applied as frame-evaluated relative volume automation, so narrative beats
    can raise or lower the bed without touching the baseline mix loudness.
    """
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
    if intensity_sections:
        filters += f",volume=volume='{_intensity_expression(intensity_sections)}':eval=frame"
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
