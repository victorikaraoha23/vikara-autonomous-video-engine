"""Audio production pipeline: narration, music, mixing, captions.

Runs as the worker's `audio` stage: the approved narration script is segmented
onto the master timeline, voiced through the configured provider, mixed with a
procedural music bed, and captioned — all before the final mux. Every output
is recorded in a per-job audio manifest with provider metadata and durations.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import build_timeline
from engine.audio import music as music_module
from engine.audio.captions import CaptionSource, build_caption_events, build_srt, build_vtt
from engine.audio.mix import MixInput, mix_audio
from engine.audio.segments import allocate_segments
from engine.audio.tts import (
    NarrationProvider,
    NarrationProviderConfigError,
    NarrationProviderError,
    build_narration_provider,
)
from engine.config import get_settings
from engine.orchestration.retry import PermanentJobError
from engine.rendering.ffmpeg import probe_audio

logger = logging.getLogger(__name__)

NARRATION_ATTEMPTS = 3


class AudioError(Exception):
    """Transient audio production failure (retryable)."""


class NarrationCapabilityError(PermanentJobError):
    """The narration provider is misconfigured (permanent)."""


def plan_job_audio(
    spec: VideoSpec,
    narration_script: str | None,
    job_id: str,
    job_dir: Path,
    include_music: bool = True,
    include_captions: bool = True,
    provider: NarrationProvider | None = None,
) -> dict:
    """Produce all audio for one job and write the audio manifest."""
    settings = get_settings()
    audio_dir = Path(job_dir) / "audio"
    narration_dir = audio_dir / "narration"
    audio_dir.mkdir(parents=True, exist_ok=True)

    if provider is None:
        try:
            provider = build_narration_provider(settings)
        except NarrationProviderConfigError as exc:
            raise NarrationCapabilityError(str(exc)) from exc

    timeline = build_timeline(spec)
    segments = allocate_segments(narration_script or "", spec, timeline)
    scene_durations = {
        entry.scene_id: entry.duration_frames / timeline.fps for entry in timeline.entries
    }

    segment_entries: list[dict] = []
    mix_inputs: list[MixInput] = []
    caption_sources: list[CaptionSource] = []
    for segment in segments:
        target = narration_dir / f"{segment.scene_id}.mp3"
        entry: dict = {
            "scene_id": segment.scene_id,
            "text": segment.text,
            "start_seconds": round(segment.start_seconds, 3),
            "scene_duration_seconds": round(scene_durations[segment.scene_id], 3),
        }
        if provider is None:
            entry.update(status="skipped", reason="no narration provider configured")
            segment_entries.append(entry)
            continue
        reused = _reuse_existing(target)
        if reused is not None:
            entry.update(reused=True, **reused)
            mix_inputs.append(MixInput(file=target, start_seconds=segment.start_seconds))
            caption_sources.append(
                CaptionSource(
                    scene_id=segment.scene_id,
                    text=segment.text,
                    start_seconds=segment.start_seconds,
                    duration_seconds=reused["duration_seconds"],
                )
            )
            segment_entries.append(entry)
            continue
        file_path, probed = _speak_with_retries(provider, segment.text, target)
        entry.update(
            status="validated",
            file=str(file_path),
            duration_seconds=round(probed["duration_seconds"], 3),
            audio_codec=probed["audio_codec"],
            provider=provider.name,
            model=getattr(provider, "model", None),
            voice=settings.narration_voice,
            duration_ratio=round(
                probed["duration_seconds"] / max(scene_durations[segment.scene_id], 0.001), 3
            ),
        )
        mix_inputs.append(MixInput(file=file_path, start_seconds=segment.start_seconds))
        caption_sources.append(
            CaptionSource(
                scene_id=segment.scene_id,
                text=segment.text,
                start_seconds=segment.start_seconds,
                duration_seconds=probed["duration_seconds"],
            )
        )
        segment_entries.append(entry)

    music_entry: dict | None = None
    if include_music:
        music_path = audio_dir / "music.wav"
        try:
            music_module.build_music_bed(
                timeline.total_seconds, music_path, volume=settings.music_volume
            )
        except (RuntimeError, ValueError) as exc:
            raise AudioError(f"Music bed failed: {exc}") from exc
        probed = probe_audio(music_path)
        music_entry = {
            "file": str(music_path),
            "source": "procedural_ffmpeg",
            "license": "original_generated_asset",
            "duration_seconds": round(probed["duration_seconds"], 3),
            "status": "validated",
        }

    mix_entry: dict | None = None
    if mix_inputs or music_entry is not None:
        mix_path = audio_dir / "final_mix.wav"
        try:
            probed = mix_audio(
                mix_inputs,
                Path(music_entry["file"]) if music_entry else None,
                mix_path,
                music_volume=settings.music_volume,
            )
        except (RuntimeError, ValueError) as exc:
            raise AudioError(f"Audio mix failed: {exc}") from exc
        mix_entry = {
            "file": str(mix_path),
            "duration_seconds": round(probed["duration_seconds"], 3),
            "narration_segments": len(mix_inputs),
            "music": music_entry is not None,
            "status": "validated",
        }

    captions_entry: dict | None = None
    if include_captions and caption_sources:
        events = build_caption_events(caption_sources)
        srt_path = Path(job_dir) / "captions.srt"
        vtt_path = Path(job_dir) / "captions.vtt"
        srt_path.write_text(build_srt(events), encoding="utf-8")
        vtt_path.write_text(build_vtt(events), encoding="utf-8")
        captions_entry = {
            "srt": str(srt_path),
            "vtt": str(vtt_path),
            "events": len(events),
            "status": "validated",
        }

    manifest = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "narration_provider": provider.name if provider else "none",
        "include_music": include_music,
        "include_captions": include_captions,
        "segments": segment_entries,
        "music": music_entry,
        "mix": mix_entry,
        "captions": captions_entry,
        "audio_present": mix_entry is not None,
    }
    manifest_path = audio_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info(
        "Audio plan ready",
        extra={
            "extra": {
                "job_id": job_id,
                "segments": len(segment_entries),
                "audio_present": manifest["audio_present"],
            }
        },
    )
    return manifest


def _reuse_existing(target: Path) -> dict | None:
    """Reuse an already-voiced segment file (retries/revisions never re-bill TTS)."""
    if not target.exists() or target.stat().st_size == 0:
        return None
    try:
        probed = probe_audio(target)
    except RuntimeError:
        return None
    return {
        "status": "validated",
        "file": str(target),
        "duration_seconds": round(probed["duration_seconds"], 3),
        "audio_codec": probed["audio_codec"],
    }


def _speak_with_retries(
    provider: NarrationProvider, text: str, target: Path
) -> tuple[Path, dict]:
    last_error: Exception | None = None
    for attempt in range(1, NARRATION_ATTEMPTS + 1):
        try:
            result = provider.speak(text, voice=get_settings().narration_voice,
                                    speed=get_settings().narration_speed)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(result.data)
            return target, probe_audio(target)
        except NarrationProviderConfigError as exc:
            raise NarrationCapabilityError(str(exc)) from exc
        except (NarrationProviderError, RuntimeError) as exc:
            last_error = exc
            logger.warning(
                "Narration production failed; retrying",
                extra={"extra": {"attempt": attempt, "error": str(exc)[:200]}},
            )
            time.sleep(min(4.0, attempt))
    raise AudioError(f"Narration failed after {NARRATION_ATTEMPTS} attempts: {last_error}")
