from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

LIBASS_DEFAULT_PLAY_RES_Y = 288.0


@dataclass(frozen=True)
class ProbeResult:
    duration_seconds: float
    width: int
    height: int
    fps: float
    video_codec: str | None
    audio_codec: str | None
    has_audio: bool
    pix_fmt: str | None = None


def _fontconfig_path() -> str | None:
    from engine.config import get_settings

    return get_settings().fontconfig_path


BUNDLED_FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
BUNDLED_FONT_FAMILY = "Inter"


def _caption_fontconfig_file() -> Path | None:
    """A minimal fontconfig config over the bundled caption fonts.

    Render hosts may ship no usable fontconfig at all; libass then renders
    captions as blank frames while the burn still exits 0. Pointing
    FONTCONFIG_FILE at a generated config over the bundled TTFs keeps the
    burn deterministic and always visible.
    """
    if not BUNDLED_FONTS_DIR.is_dir() or not any(BUNDLED_FONTS_DIR.glob("*.ttf")):
        return None
    cache_dir = BUNDLED_FONTS_DIR.parent / ".fontconfig-cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    conf_path = cache_dir / "fonts.conf"
    fonts = str(BUNDLED_FONTS_DIR).replace("&", "&amp;")
    conf_path.write_text(
        "<?xml version=\"1.0\"?>\n"
        "<!DOCTYPE fontconfig SYSTEM \"fonts.dtd\">\n"
        "<fontconfig>\n"
        f"  <dir>{fonts}</dir>\n"
        f"  <cachedir>{cache_dir}</cachedir>\n"
        "  <match target=\"pattern\">\n"
        "    <test name=\"family\"><string>Arial</string></test>\n"
        f"    <edit name=\"family\" mode=\"assign\" binding=\"strong\"><string>{BUNDLED_FONT_FAMILY}</string></edit>\n"
        "  </match>\n"
        "</fontconfig>\n",
        encoding="utf-8",
    )
    return conf_path


def _tool_paths() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        return ffmpeg, ffprobe
    try:
        from static_ffmpeg import run

        static_ffmpeg_path, static_ffprobe_path = (
            run.get_or_fetch_platform_executables_else_raise()
        )
        return ffmpeg or static_ffmpeg_path, ffprobe or static_ffprobe_path
    except Exception:
        pass
    try:
        import imageio_ffmpeg

        if not ffmpeg:
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        if not ffprobe:
            raise FileNotFoundError("ffprobe unavailable")
    except FileNotFoundError:
        pass
    if not ffmpeg or not ffprobe:
        raise RuntimeError("ffmpeg and ffprobe binaries are required")
    return ffmpeg, ffprobe


def probe(path: Path) -> ProbeResult:
    _, ffprobe = _tool_paths()
    result = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt",
            "-show_entries", "format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr[-2000:]}")
    data = json.loads(result.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise RuntimeError(f"No video stream in {path}")
    num, _, den = video.get("r_frame_rate", "0/1").partition("/")
    fps = float(num) / float(den or 1)
    audio = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    duration_raw = data.get("format", {}).get("duration")
    return ProbeResult(
        duration_seconds=float(duration_raw) if duration_raw is not None else 0.0,
        width=video["width"],
        height=video["height"],
        fps=fps,
        video_codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name") if audio else None,
        has_audio=audio is not None,
        pix_fmt=video.get("pix_fmt"),
    )


def normalise_clip(
    input_path: Path, output_path: Path, width: int, height: int, fps: int
) -> Path:
    """Re-encode a scene clip to the target resolution/fps/pixel format."""
    ffmpeg, _ = _tool_paths()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-i", str(input_path),
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                   f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},"
                   "format=yuv420p",
            "-an",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17",
            "-profile:v", "high", "-level", "4.1",
            str(output_path),
        ],
        capture_output=True, text=True, timeout=1800,
    )
    if result.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"Clip normalisation failed: {result.stderr[-3000:]}")
    return output_path


def concat_clips(clips: list[Path], output_path: Path) -> Path:
    """Concatenate normalised clips (identical codecs/size) without re-encoding."""
    if not clips:
        raise ValueError("No clips to concatenate")
    ffmpeg, _ = _tool_paths()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    list_path = output_path.parent / "concat_list.txt"
    list_path.write_text(
        "".join(f"file '{clip.resolve()}'\n" for clip in clips), encoding="utf-8"
    )
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(list_path),
            "-c", "copy", "-movflags", "+faststart",
            str(output_path),
        ],
        capture_output=True, text=True, timeout=1800,
    )
    if result.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"Clip concatenation failed: {result.stderr[-3000:]}")
    return output_path


def probe_audio(path: Path) -> dict:
    """Probe an audio-only file; returns duration_seconds and codec."""
    _, ffprobe = _tool_paths()
    result = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "stream=codec_type,codec_name",
            "-show_entries", "format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr[-2000:]}")
    data = json.loads(result.stdout)
    audio = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    if audio is None:
        raise RuntimeError(f"No audio stream in {path}")
    duration_raw = data.get("format", {}).get("duration")
    return {
        "duration_seconds": float(duration_raw) if duration_raw is not None else 0.0,
        "audio_codec": audio.get("codec_name"),
    }


def mux_audio(video_path: Path, audio_path: Path, output_path: Path) -> Path:
    """Multiplex an audio track into a video without re-encoding the video."""
    ffmpeg, _ = _tool_paths()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-i", str(video_path),
            "-i", str(audio_path),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_path),
        ],
        capture_output=True, text=True, timeout=1800,
    )
    if result.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"Audio mux failed: {result.stderr[-3000:]}")
    return output_path


def extract_thumbnail(video_path: Path, output_path: Path, at_second: float = 1.0) -> Path:
    ffmpeg, _ = _tool_paths()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-ss", str(max(0.0, at_second)), "-i", str(video_path),
            "-frames:v", "1", "-q:v", "2", str(output_path),
        ],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0 or not output_path.exists():
        raise RuntimeError(f"Thumbnail extraction failed: {result.stderr[-2000:]}")
    return output_path


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def burn_subtitles(
    video_path: Path,
    subtitles_path: Path,
    output_path: Path,
    *,
    font_name: str = BUNDLED_FONT_FAMILY,
    font_size: int = 40,
    margin_vertical: int = 120,
) -> Path:
    """Burn SRT captions into the video with a mobile-safe, high-contrast style.

    The original audio stream is copied unchanged. Caption rendering is a
    deliberate re-encode and fails loudly if FFmpeg lacks the subtitles filter.
    `font_size` and `margin_vertical` are canvas pixels on the composed video
    (brand caption scale and caption band); they are converted to libass
    units against libass's default 288-unit PlayResY so captions land in the
    bottom caption band at any resolution.
    """
    ffmpeg, _ = _tool_paths()
    video_path = Path(video_path)
    subtitles_path = Path(subtitles_path)
    output_path = Path(output_path)
    if not video_path.is_file() or not subtitles_path.is_file():
        raise FileNotFoundError("Video and subtitle files must both exist")

    # FFmpeg filter syntax has its own escaping rules; normalise Windows paths
    # and escape characters that would otherwise terminate the filter argument.
    subtitle_name = str(subtitles_path.resolve()).replace("\\", "/")
    subtitle_name = subtitle_name.replace(":", r"\:").replace("'", r"\'")
    fonts_dir_name = str(BUNDLED_FONTS_DIR.resolve()).replace("\\", "/")
    fonts_dir_name = fonts_dir_name.replace(":", r"\:").replace("'", r"\'")
    probe_result = probe(video_path)
    libass_scale = LIBASS_DEFAULT_PLAY_RES_Y / max(probe_result.height, 1)
    ass_font_size = max(1, round(font_size * libass_scale))
    ass_margin = max(1, round(margin_vertical * libass_scale))
    style = (
        f"FontName={font_name},FontSize={ass_font_size},"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&HCC000000,"
        "BorderStyle=3,Outline=2,Shadow=0,"
        f"MarginV={ass_margin},Alignment=2"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg, "-y", "-v", "error",
        "-i", str(video_path),
        "-vf", f"subtitles='{subtitle_name}':fontsdir='{fonts_dir_name}':force_style='{style}'",
        "-c:v", "libx264", "-preset", "slow", "-crf", "17",
        "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
    ]
    if probe_result.has_audio:
        command += ["-c:a", "copy"]
    else:
        command += ["-an"]
    command.append(str(output_path))
    env = dict(os.environ)
    fontconfig_path = _fontconfig_path()
    if fontconfig_path:
        env["FONTCONFIG_PATH"] = fontconfig_path
    elif "FONTCONFIG_FILE" not in env:
        bundled = _caption_fontconfig_file()
        if bundled is not None:
            env["FONTCONFIG_FILE"] = str(bundled)
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=1800, env=env
    )
    if result.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Caption burn-in failed: {result.stderr[-3000:]}")
    return output_path
