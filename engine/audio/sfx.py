"""Small, original procedural sound-effect library for deterministic video timing."""

from __future__ import annotations

import subprocess
from pathlib import Path

from engine.rendering.ffmpeg import _tool_paths

SOUND_EFFECTS = {
    "whoosh": {
        "source": "anoisesrc=color=white:sample_rate=48000:duration=0.42",
        "filter": "highpass=f=250,lowpass=f=6500,afade=t=in:st=0:d=0.04,afade=t=out:st=0.12:d=0.30,volume=0.18",
        "duration": 0.42,
    },
    "tick": {
        "source": "sine=frequency=1250:sample_rate=48000:duration=0.10",
        "filter": "highpass=f=700,afade=t=in:st=0:d=0.003,afade=t=out:st=0.015:d=0.085,volume=0.12",
        "duration": 0.10,
    },
    "impact": {
        "source": "sine=frequency=78:sample_rate=48000:duration=0.46",
        "filter": "lowpass=f=180,afade=t=in:st=0:d=0.008,afade=t=out:st=0.06:d=0.40,volume=0.24",
        "duration": 0.46,
    },
}


def build_sound_effect(event: str, output_path: Path) -> dict:
    """Render a short original SFX asset; unknown events are rejected."""
    if event not in SOUND_EFFECTS:
        raise ValueError(f"Unsupported sound effect: {event}")
    ffmpeg, _ = _tool_paths()
    settings = SOUND_EFFECTS[event]
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "lavfi", "-i", settings["source"],
            "-af", settings["filter"],
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Sound effect generation failed ({event}): {result.stderr[-1000:]}")
    return {
        "event": event,
        "file": str(output_path),
        "duration_seconds": settings["duration"],
        "source": "procedural_ffmpeg",
        "license": "original_generated_asset",
        "status": "validated",
    }
