"""Narration timing sync: fit voiced segments into their scene slots.

The director allots each scene a duration; synthesis rarely lands exactly on
it. When a voiced segment would overrun its scene, it is time-stretched with
ffmpeg's atempo filter (pitch-preserving) up to a bounded ceiling so speech
ends before the scene cuts. Every fit result is recorded in the audio
manifest so QA and revisions can see exactly what was adjusted.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from engine.rendering.ffmpeg import _tool_paths, probe_audio

logger = logging.getLogger(__name__)

MAX_TEMPO = 1.35
TAIL_MARGIN_SECONDS = 0.2
MIN_BUDGET_SECONDS = 0.3


def _sidecar(path: Path) -> Path:
    return path.with_name(f"{path.stem}.sync.json")


def fit_segment_to_scene(
    path: Path,
    scene_duration: float,
    *,
    lead_in: float = 0.0,
    max_tempo: float = MAX_TEMPO,
    tail_margin: float = TAIL_MARGIN_SECONDS,
) -> dict:
    """Speed a segment up (bounded) when it would overrun its scene slot."""
    path = Path(path)
    probed = probe_audio(path)
    original = probed["duration_seconds"]
    result = {
        "original_duration_seconds": round(original, 3),
        "fitted_duration_seconds": round(original, 3),
        "tempo": 1.0,
        "fitted": False,
        "already_fitted": False,
    }
    marker = _sidecar(path)
    if marker.exists():
        result["already_fitted"] = True
        return result
    budget = scene_duration - lead_in - tail_margin
    if budget < MIN_BUDGET_SECONDS or original <= budget:
        return result
    tempo = round(min(max_tempo, original / budget), 3)
    if tempo <= 1.001:
        return result
    fitted_path = path.with_name(f"{path.stem}.fitted{path.suffix}")
    try:
        ffmpeg, _ = _tool_paths()
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-i", str(path),
                "-filter:a", f"atempo={tempo}",
                str(fitted_path),
            ],
            check=True,
            capture_output=True,
        )
        re_probed = probe_audio(fitted_path)
        if re_probed["duration_seconds"] > original:
            raise RuntimeError("tempo filter did not shorten the audio")
        fitted_path.replace(path)
        marker.write_text(
            json.dumps(
                {"tempo": tempo, "original_duration_seconds": round(original, 3)}
            ),
            encoding="utf-8",
        )
    except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
        logger.warning(
            "Narration sync fit failed; keeping original timing",
            extra={"extra": {"file": str(path), "error": str(exc)[:200]}},
        )
        return result
    result.update(
        fitted=True,
        tempo=tempo,
        fitted_duration_seconds=round(re_probed["duration_seconds"], 3),
    )
    return result
