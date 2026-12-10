"""Technical QA: deterministic, inexpensive validation of the finished video.

Every check is a hard fact about the produced file — metadata, duration,
dimensions, codecs, audio levels, asset presence, scene order. Black-frame and
frozen-frame detection run as warnings because legitimate dark or static
typography scenes can trigger them. Failures block the job; warnings are
recorded for human review.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import build_timeline
from engine.config import get_settings
from engine.rendering.ffmpeg import _tool_paths, probe

logger = logging.getLogger(__name__)

MAX_AUDIO_VOLUME_DB = -0.1
MIN_INTEGRATED_LUFS = -18.0
MAX_INTEGRATED_LUFS = -14.0
BLACKDETECT_FILTER = "blackdetect=d=0.5:pic_th=0.98"
FREEZEDETECT_FILTER = "freezedetect=n=0.003:d=2.0"


def _run_filter(video_path: Path, filter_expr: str) -> str:
    ffmpeg, _ = _tool_paths()
    result = subprocess.run(
        [ffmpeg, "-i", str(video_path), "-vf", filter_expr, "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=900,
    )
    return result.stderr


def _audio_max_volume(video_path: Path) -> float | None:
    ffmpeg, _ = _tool_paths()
    result = subprocess.run(
        [ffmpeg, "-i", str(video_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, timeout=900,
    )
    match = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", result.stderr)
    return float(match.group(1)) if match else None


def _audio_integrated_loudness(video_path: Path) -> float | None:
    """Measure integrated programme loudness using FFmpeg's EBU R128 filter."""
    ffmpeg, _ = _tool_paths()
    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-i", str(video_path),
            "-filter_complex", "ebur128=framelog=verbose",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, timeout=900,
    )
    matches = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", result.stderr)
    return float(matches[-1]) if matches else None


def run_technical_qa(
    spec: VideoSpec,
    output_dir: Path,
    audio_manifest: dict | None = None,
    include_captions: bool = True,
    require_audio: bool = False,
    require_burned_captions: bool = False,
) -> dict:
    """Validate the rendered job output; returns the technical report dict."""
    settings = get_settings()
    output_dir = Path(output_dir)
    final_path = output_dir / "final.mp4"
    checks: list[dict] = []

    def check(name: str, passed: bool | None, detail: str, *, warn_only: bool = False) -> None:
        if passed is None:
            status = "warn"
        elif passed:
            status = "pass"
        else:
            status = "warn" if warn_only else "fail"
        checks.append({"name": name, "status": status, "detail": detail})

    timeline = build_timeline(spec)
    total_seconds = timeline.total_seconds
    scene_ids = [scene.scene_id for scene in spec.scenes]

    if not final_path.exists():
        check("file_integrity", False, f"Final MP4 missing: {final_path}")
        return _report(final_path, checks)
    try:
        probed = probe(final_path)
    except Exception as exc:
        check("file_integrity", False, f"Final MP4 could not be decoded: {exc}")
        return _report(final_path, checks)
    check("file_integrity", True, f"Decoded OK ({probed.video_codec})")

    tolerance = max(settings.qa_duration_tolerance_seconds, 0.05 * total_seconds)
    duration_ok = abs(probed.duration_seconds - total_seconds) <= tolerance
    check(
        "duration", duration_ok,
        f"actual {probed.duration_seconds:.2f}s vs planned {total_seconds:.2f}s "
        f"(tolerance {tolerance:.2f}s)",
    )

    check(
        "resolution",
        (probed.width, probed.height) == (spec.width, spec.height),
        f"actual {probed.width}x{probed.height} vs requested {spec.width}x{spec.height}",
    )
    fps_ok = probed.fps is not None and abs(probed.fps - spec.fps) <= 0.1
    check("frame_rate", fps_ok, f"actual {probed.fps} vs requested {spec.fps}")
    check(
        "encoding",
        probed.video_codec == "h264" and final_path.suffix == ".mp4",
        f"codec {probed.video_codec}, container {final_path.suffix}",
    )
    check(
        "pixel_format",
        probed.pix_fmt == "yuv420p",
        f"pixel format {probed.pix_fmt or 'unknown'} (required: yuv420p, 8-bit 4:2:0)",
    )

    audio_manifest = audio_manifest or {}
    audio_expected = bool(audio_manifest.get("audio_present"))
    if require_audio and not audio_expected:
        check("audio_present", False, "Production profile requires an audio mix")
    elif audio_expected and not probed.has_audio:
        check("audio_present", False, "Audio mix exists but the MP4 has no audio track")
    else:
        check(
            "audio_present",
            True,
            "present" if probed.has_audio else "not required (no mix produced)",
        )
    if probed.has_audio:
        max_volume = _audio_max_volume(final_path)
        if max_volume is None:
            check(
                "audio_clipping", False if require_audio else None,
                "Could not measure peak audio level", warn_only=not require_audio,
            )
        else:
            check(
                "audio_clipping", max_volume <= MAX_AUDIO_VOLUME_DB,
                f"peak level {max_volume:.1f} dBFS (ceiling {MAX_AUDIO_VOLUME_DB} dBFS)",
            )
        integrated_lufs = _audio_integrated_loudness(final_path)
        if integrated_lufs is None:
            check(
                "audio_loudness",
                False if require_audio else None,
                "Could not measure integrated loudness",
                warn_only=not require_audio,
            )
        else:
            loudness_ok = MIN_INTEGRATED_LUFS <= integrated_lufs <= MAX_INTEGRATED_LUFS
            check(
                "audio_loudness",
                loudness_ok,
                f"integrated loudness {integrated_lufs:.1f} LUFS "
                f"(target range {MIN_INTEGRATED_LUFS:.0f} to {MAX_INTEGRATED_LUFS:.0f} LUFS)",
                warn_only=not require_audio,
            )

    narration_validated = any(
        s.get("status") == "validated" for s in audio_manifest.get("segments", [])
    )
    captions_path = output_dir / "captions.srt"
    if narration_validated and include_captions:
        check(
            "captions", captions_path.exists(),
            "captions.srt present" if captions_path.exists() else "captions.srt missing",
        )
    elif narration_validated:
        check("captions", True, "captions disabled by request")
    else:
        check(
            "captions", True,
            "narration not produced (no provider or no script); captions not expected",
        )

    asset_manifest_path = output_dir / "assets" / "manifest.json"
    if asset_manifest_path.exists():
        assets = json.loads(asset_manifest_path.read_text(encoding="utf-8")).get("assets", [])
        missing = [
            a["file"] for a in assets
            if a.get("status") == "validated" and not Path(a["file"]).exists()
        ]
        check(
            "missing_assets", not missing,
            f"{len(assets)} assets referenced" if not missing
            else f"missing library files: {missing[:3]}",
        )
    else:
        check("missing_assets", True, "no asset manifest (no assets needed)")

    render_manifest_path = output_dir / "manifest.json"
    if render_manifest_path.exists():
        render_manifest = json.loads(render_manifest_path.read_text(encoding="utf-8"))
        render_timeline = render_manifest.get("timeline", {})
        rendered_ids = [s["scene_id"] for s in render_timeline.get("scenes", [])]
        check(
            "scene_order", rendered_ids == scene_ids,
            "matches storyboard" if rendered_ids == scene_ids
            else f"rendered {rendered_ids} vs storyboard {scene_ids}",
        )
        if require_burned_captions:
            burned = bool(render_manifest.get("captions_burned_in"))
            check(
                "captions_burned_in", burned,
                "captions are burned into the MP4" if burned
                else "production profile requires burned-in captions",
            )
    else:
        check("scene_order", None, "render manifest missing")
        if require_burned_captions:
            check("captions_burned_in", False, "render manifest missing; burn-in cannot be verified")

    black_stderr = _run_filter(final_path, BLACKDETECT_FILTER)
    black_sections = black_stderr.count("black_start")
    check(
        "black_frames", black_sections == 0,
        f"{black_sections} black section(s) detected" if black_sections else "none",
        warn_only=True,
    )
    freeze_stderr = _run_filter(final_path, FREEZEDETECT_FILTER)
    freezes = freeze_stderr.count("freeze_start")
    check(
        "frozen_frames", freezes == 0,
        f"{freezes} long still section(s) detected" if freezes else "none",
        warn_only=True,
    )

    return _report(final_path, checks)


def _report(final_path: Path, checks: list[dict]) -> dict:
    failed = [c for c in checks if c["status"] == "fail"]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "output_file": str(final_path),
        "passed": not failed,
        "checks": checks,
        "failures": [c["name"] for c in failed],
    }
    logger.info(
        "Technical QA finished",
        extra={"extra": {"passed": report["passed"], "failures": report["failures"]}},
    )
    return report
