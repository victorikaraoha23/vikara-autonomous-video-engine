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
from engine.audio.sfx import build_sound_effect
from engine.audio.sync import fit_segment_to_scene
from engine.audio.tones import resolve_narration_delivery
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

MUSIC_INTENSITY_BY_ROLE = {
    "hook": 1.25,
    "curiosity": 1.0,
    "context": 0.9,
    "conflict": 1.1,
    "escalation": 1.35,
    "revelation": 1.2,
    "explanation": 0.9,
    "reflection": 0.85,
    "resolution": 1.0,
    "cta": 1.1,
    "development": 1.0,
    "key_insight": 1.15,
}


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
    tone: str | None = None,
    beat_roles: dict[str, str] | None = None,
) -> dict:
    """Produce all audio for one job and write the audio manifest."""
    settings = get_settings()
    tone_name = tone or settings.narration_tone
    delivery_voice, delivery_speed = resolve_narration_delivery(
        tone_name, settings.narration_voice, settings.narration_speed
    )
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
    sound_effect_entries: list[dict] = []
    for segment in segments:
        target = narration_dir / f"{segment.scene_id}.mp3"
        scene_duration = scene_durations[segment.scene_id]
        lead_in = round(min(0.2, scene_duration * 0.06), 3)
        start = round(segment.start_seconds + lead_in, 3)
        entry: dict = {
            "scene_id": segment.scene_id,
            "text": segment.text,
            "start_seconds": start,
            "scene_duration_seconds": round(scene_duration, 3),
        }
        reused = _reuse_existing(target)
        if reused is not None:
            entry.update(reused=True, **reused)
            sync = fit_segment_to_scene(target, scene_duration, lead_in=lead_in)
        elif provider is None:
            entry.update(status="skipped", reason="no narration provider configured")
            segment_entries.append(entry)
            continue
        else:
            file_path, probed = _speak_with_retries(
                provider, segment.text, target, delivery_voice, delivery_speed
            )
            entry.update(
                status="validated",
                file=str(file_path),
                duration_seconds=round(probed["duration_seconds"], 3),
                audio_codec=probed["audio_codec"],
                provider=provider.name,
                model=getattr(provider, "model", None),
            )
            sync = fit_segment_to_scene(file_path, scene_duration, lead_in=lead_in)
        if sync.get("error") or sync.get("still_overruns"):
            raise PermanentJobError(
                f"{segment.scene_id}: narration cannot fit its scene slot: "
                f"{sync.get('error') or 'fitted audio still overruns the scene'}"
            )
        duration = sync["fitted_duration_seconds"]
        entry.update(
            voice=delivery_voice,
            speed=delivery_speed,
            sync=sync,
            duration_seconds=duration,
            duration_ratio=round(duration / max(scene_duration, 0.001), 3),
        )
        mix_inputs.append(MixInput(file=target, start_seconds=start))
        caption_sources.append(
            CaptionSource(
                scene_id=segment.scene_id,
                text=segment.text,
                start_seconds=start,
                duration_seconds=duration,
            )
        )
        segment_entries.append(entry)

    # Avoid introducing an audio track into explicitly silent jobs.
    if include_music or narration_script:
        # Generate restrained, deterministic sound accents from scene semantics.
        sfx_dir = audio_dir / "sfx"
        for scene_index, (scene, timeline_entry) in enumerate(zip(spec.scenes, timeline.entries)):
            scene_start = timeline_entry.start_frame / timeline.fps
            scene_duration = timeline_entry.duration_frames / timeline.fps
            declared = list(getattr(scene, "audio_events", None) or [])
            declared_silence = getattr(scene, "audio_events", None) is not None
            events: list[tuple[str, float]] = []
            if declared:
                for item in declared:
                    events.append((item.event, scene_start + scene_duration * item.at))
            elif not declared_silence:
                if scene_index > 0:
                    events.append(("whoosh", scene_start + 0.03))
                if scene.type == "cinematic_hook":
                    events.append(("impact", scene_start + 0.05))
                elif scene.type == "concept_diagram":
                    events.append(("tick", scene_start + scene_duration * 0.52))
                elif scene.type == "process_flow":
                    steps = getattr(scene, "steps", [])
                    for step_index in range(min(len(steps), 4)):
                        events.append((
                            "tick",
                            scene_start + scene_duration * (step_index + 1) / (len(steps) + 1),
                        ))
                elif scene.type == "quote_insight":
                    events.append(("impact", scene_start + scene_duration * 0.62))
                elif scene.type == "atmospheric_metaphor":
                    events.append(("whoosh", scene_start + scene_duration * 0.35))

            for event_index, (event_name, start_seconds) in enumerate(events):
                target = sfx_dir / f"{scene.scene_id}_{event_name}_{event_index}.wav"
                try:
                    effect = build_sound_effect(event_name, target)
                except (RuntimeError, ValueError) as exc:
                    raise AudioError(f"Sound effect generation failed for {scene.scene_id}: {exc}") from exc
                effect.update(scene_id=scene.scene_id, start_seconds=round(start_seconds, 3))
                sound_effect_entries.append(effect)
                mix_inputs.append(MixInput(file=target, start_seconds=start_seconds, kind="sfx"))

    music_entry: dict | None = None
    if include_music:
        music_path = audio_dir / "music.wav"
        intensity_sections: list[tuple[float, float, float]] = []
        if beat_roles:
            for entry in timeline.entries:
                role = beat_roles.get(entry.scene_id)
                multiplier = MUSIC_INTENSITY_BY_ROLE.get(role, 1.0) if role else 1.0
                if multiplier != 1.0:
                    intensity_sections.append(
                        (
                            round(entry.start_frame / timeline.fps, 3),
                            round(entry.end_frame / timeline.fps, 3),
                            multiplier,
                        )
                    )
        try:
            music_module.build_music_bed(
                timeline.total_seconds,
                music_path,
                volume=settings.music_volume,
                intensity_sections=intensity_sections or None,
            )
        except (RuntimeError, ValueError) as exc:
            raise AudioError(f"Music bed failed: {exc}") from exc
        probed = probe_audio(music_path)
        music_entry = {
            "file": str(music_path),
            "source": "procedural_ffmpeg",
            "license": "original_generated_asset",
            "duration_seconds": round(probed["duration_seconds"], 3),
            "intensity_sections": [
                {"start_seconds": start, "end_seconds": end, "multiplier": multiplier}
                for start, end, multiplier in intensity_sections
            ],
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
            "narration_segments": sum(1 for item in mix_inputs if item.kind == "narration"),
            "sound_effects": sum(1 for item in mix_inputs if item.kind == "sfx"),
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

    fitted_segments = sum(
        1 for item in segment_entries if isinstance(item.get("sync"), dict) and item["sync"]["fitted"]
    )
    tempos = [
        item["sync"]["tempo"]
        for item in segment_entries
        if isinstance(item.get("sync"), dict) and item["sync"]["fitted"]
    ]
    manifest = {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "narration_provider": provider.name if provider else "none",
        "tone": tone_name,
        "delivery_voice": delivery_voice,
        "sync": {
            "fitted_segments": fitted_segments,
            "max_tempo": max(tempos, default=1.0),
        },
        "include_music": include_music,
        "include_captions": include_captions,
        "segments": segment_entries,
        "sound_effects": sound_effect_entries,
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
    provider: NarrationProvider,
    text: str,
    target: Path,
    voice: str,
    speed: float,
) -> tuple[Path, dict]:
    last_error: Exception | None = None
    for attempt in range(1, NARRATION_ATTEMPTS + 1):
        try:
            result = provider.speak(text, voice=voice, speed=speed)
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
