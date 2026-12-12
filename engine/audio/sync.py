"""Narration timing sync: fit voiced segments into their scene slots.

The director allots each scene a duration; synthesis rarely lands exactly on
it. When a voiced segment would overrun its scene, it is time-stretched with
ffmpeg's atempo filter (pitch-preserving) up to a bounded ceiling so speech
ends before the scene cuts.

Fit results are cached in a versioned sidecar next to the audio so repeated
production runs never re-fit (and never double-stretch) already-fitted audio.
The sidecar records the source audio hash, the scene duration, and the lead-in
and tail margins used for the fit; when any of them change, the cache is
invalidated and the fit is redone from the preserved original take. When
speech still cannot fit its slot at the maximum tempo, the result reports an
overrun instead of silently accepting it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
from pathlib import Path

from engine.rendering.ffmpeg import _tool_paths, probe_audio

logger = logging.getLogger(__name__)

MAX_TEMPO = 1.35
TAIL_MARGIN_SECONDS = 0.2
MIN_BUDGET_SECONDS = 0.3
SIDECAR_VERSION = 2
DURATION_EPSILON_SECONDS = 0.05


def _sidecar(path: Path) -> Path:
    return path.with_name(f"{path.stem}.sync.json")


def _source_backup(path: Path) -> Path:
    return path.with_name(f"{path.stem}.source{path.suffix}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_sidecar(marker: Path) -> dict | None:
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(
            "Corrupt narration sync sidecar; refitting from source",
            extra={"extra": {"file": str(marker), "error": str(exc)[:200]}},
        )
        return None
    return data if isinstance(data, dict) else None


def _params_match(sidecar: dict, scene_duration: float, lead_in: float, tail_margin: float, max_tempo: float) -> bool:
    def close(recorded: object, expected: float) -> bool:
        return isinstance(recorded, (int, float)) and abs(float(recorded) - expected) <= DURATION_EPSILON_SECONDS

    return (
        sidecar.get("version") == SIDECAR_VERSION
        and close(sidecar.get("scene_duration_seconds"), scene_duration)
        and close(sidecar.get("lead_in_seconds"), lead_in)
        and close(sidecar.get("tail_margin_seconds"), tail_margin)
        and close(sidecar.get("max_tempo"), max_tempo)
    )


def fit_segment_to_scene(
    path: Path,
    scene_duration: float,
    *,
    lead_in: float = 0.0,
    max_tempo: float = MAX_TEMPO,
    tail_margin: float = TAIL_MARGIN_SECONDS,
) -> dict:
    """Speed a segment up (bounded) when it would overrun its scene slot.

    Returns a dict describing the fit; ``still_overruns`` is True when speech
    cannot fit the slot even at ``max_tempo``, and ``error`` is set when the
    fit itself failed. Callers must treat both as production failures rather
    than accepting the recorded timing.
    """
    path = Path(path)
    budget = scene_duration - lead_in - tail_margin

    result: dict = {
        "original_duration_seconds": 0.0,
        "fitted_duration_seconds": 0.0,
        "tempo": 1.0,
        "fitted": False,
        "already_fitted": False,
        "scene_duration_seconds": round(scene_duration, 3),
        "lead_in_seconds": round(lead_in, 3),
        "tail_margin_seconds": round(tail_margin, 3),
        "budget_seconds": round(budget, 3),
        "source_sha256": None,
        "source_backed_up": False,
        "required_tempo": 1.0,
        "still_overruns": False,
        "error": None,
    }
    if budget < MIN_BUDGET_SECONDS:
        result["error"] = (
            f"scene budget {budget:.2f}s after margins is below the "
            f"{MIN_BUDGET_SECONDS}s minimum; lengthen the scene"
        )
        return result

    marker = _sidecar(path)
    sidecar = _read_sidecar(marker) if marker.exists() else None
    if marker.exists() and sidecar is None:
        try:
            marker.unlink()
        except OSError:
            pass

    backup = _source_backup(path)
    source = backup if backup.exists() else path
    source_is_current = source == path
    probed = probe_audio(source)
    original = probed["duration_seconds"]
    result["original_duration_seconds"] = round(original, 3)
    result["source_sha256"] = _sha256(source)
    result["source_backed_up"] = not source_is_current

    cached_params_match = sidecar is not None and _params_match(
        sidecar, scene_duration, lead_in, tail_margin, max_tempo
    )
    cached_source_matches = (
        sidecar is not None and sidecar.get("source_sha256") == result["source_sha256"]
    )
    if sidecar is not None and cached_params_match and cached_source_matches and not source_is_current:
        current = probe_audio(path)["duration_seconds"]
        result["already_fitted"] = True
        result["tempo"] = float(sidecar.get("tempo", 1.0))
        result["fitted_duration_seconds"] = round(current, 3)
        result["still_overruns"] = current > budget
        if result["still_overruns"]:
            result["error"] = (
                f"fitted narration {current:.2f}s still exceeds the {budget:.2f}s "
                "scene budget; shorten the narration or lengthen the scene"
            )
        return result

    required_tempo = original / budget
    result["required_tempo"] = round(required_tempo, 3)
    if source_is_current and sidecar is not None and required_tempo > 1.001:
        result["still_overruns"] = True
        result["error"] = (
            "narration was fitted by an older sync run and no source take is "
            "preserved; refitting would compound the stretch. Shorten the "
            "narration, lengthen the scene, or regenerate the narration audio"
        )
        return result
    if required_tempo > max_tempo:
        result["still_overruns"] = True
        result["error"] = (
            f"narration needs tempo {required_tempo:.2f} to fit the scene but the "
            f"ceiling is {max_tempo:.2f}; shorten the narration or lengthen the scene"
        )
        return result
    if required_tempo <= 1.001:
        if not source_is_current and path != source:
            shutil.copyfile(source, path)
        current = probe_audio(path)["duration_seconds"]
        result["fitted_duration_seconds"] = round(current, 3)
        result["still_overruns"] = current > budget
        return result

    fitted_path = path.with_name(f"{path.stem}.fitted{path.suffix}")
    try:
        ffmpeg, _ = _tool_paths()
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-i", str(source),
                "-filter:a", f"atempo={round(required_tempo, 3)}",
                str(fitted_path),
            ],
            check=True,
            capture_output=True,
        )
        re_probed = probe_audio(fitted_path)
        if re_probed["duration_seconds"] > original:
            raise RuntimeError("tempo filter did not shorten the audio")
        if source_is_current:
            shutil.copyfile(path, backup)
            result["source_backed_up"] = True
        fitted_path.replace(path)
        marker.write_text(
            json.dumps(
                {
                    "version": SIDECAR_VERSION,
                    "tempo": round(required_tempo, 3),
                    "original_duration_seconds": round(original, 3),
                    "fitted_duration_seconds": round(re_probed["duration_seconds"], 3),
                    "scene_duration_seconds": round(scene_duration, 3),
                    "lead_in_seconds": round(lead_in, 3),
                    "tail_margin_seconds": round(tail_margin, 3),
                    "max_tempo": round(max_tempo, 3),
                    "source_sha256": result["source_sha256"],
                }
            ),
            encoding="utf-8",
        )
    except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
        logger.warning(
            "Narration sync fit failed",
            extra={"extra": {"file": str(path), "error": str(exc)[:200]}},
        )
        result["error"] = f"narration fit failed: {str(exc)[:200]}"
        return result

    result.update(
        fitted=True,
        tempo=round(required_tempo, 3),
        fitted_duration_seconds=round(re_probed["duration_seconds"], 3),
    )
    result["still_overruns"] = re_probed["duration_seconds"] > budget
    if result["still_overruns"]:
        result["error"] = (
            f"fitted narration {re_probed['duration_seconds']:.2f}s still exceeds "
            f"the {budget:.2f}s scene budget"
        )
    return result


SCENE_TAIL_BREATH_SECONDS = 0.4
MIN_RETIMED_SCENE_SECONDS = 2.5
LEAD_IN_CAP_SECONDS = 0.2
LEAD_IN_SCENE_FRACTION = 0.06
RETIME_EPSILON_SECONDS = 0.1


def retime_spec_to_narration(
    spec: "VideoSpec",
    narration_dir: Path,
    *,
    tail_breath_seconds: float = SCENE_TAIL_BREATH_SECONDS,
    min_scene_seconds: float = MIN_RETIMED_SCENE_SECONDS,
) -> "VideoSpec | None":
    """Shrink scenes to their narration so scenes cut right after speech.

    Dead air between the end of a scene's narration and the next scene's cut
    reads as a stalled edit. When voiced narration for a scene is shorter than
    the scene slot, the scene duration is tightened to lead-in + narration +
    a short breath, so the cut lands immediately after the line. Scenes without
    narration audio keep their duration, and scenes are never lengthened.

    Returns a new VideoSpec, or None when every scene already fits its narration.
    """
    from engine.animation.scene_spec import VideoSpec as _VideoSpec

    dumped = spec.model_dump()
    changed = False
    for scene in dumped["scenes"]:
        scene_id = scene["scene_id"]
        narration_path = narration_dir / f"{scene_id}.mp3"
        if not narration_path.is_file() or narration_path.stat().st_size == 0:
            continue
        try:
            probed = probe_audio(narration_path)
        except RuntimeError:
            continue
        narration_seconds = float(probed.get("duration_seconds") or 0.0)
        if narration_seconds <= 0:
            continue
        current = float(scene["duration_seconds"])
        lead_in = min(LEAD_IN_CAP_SECONDS, current * LEAD_IN_SCENE_FRACTION)
        needed = max(
            min_scene_seconds,
            round(lead_in + narration_seconds + tail_breath_seconds, 3),
        )
        if needed >= current - RETIME_EPSILON_SECONDS:
            continue
        scene["duration_seconds"] = needed
        changed = True
    if not changed:
        return None
    return _VideoSpec.model_validate(dumped)
