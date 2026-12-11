from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from tests.conftest import reset_database

from engine.animation.scene_spec import VideoSpec
from engine.animation.timeline import build_timeline
from engine.audio.production import (
    AudioError,
    NarrationCapabilityError,
    plan_job_audio,
)
from engine.audio.tts import NarrationProviderConfigError, NarrationResult
from engine.database.session import create_all, get_engine


@pytest.fixture(autouse=True)
def _db():
    reset_database()
    create_all(get_engine())


def _spec(durations: list[float]) -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "t",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": f"scene_{i + 1:03d}",
                    "duration_seconds": d,
                    "title": f"Scene {i}",
                    "background": "gradient",
                }
                for i, d in enumerate(durations)
            ],
        }
    )


def _wav_bytes(duration_seconds: float = 0.5, rate: int = 8000) -> bytes:
    import io

    buffer = io.BytesIO()
    frames = int(duration_seconds * rate)
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(
            b"".join(
                struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / rate)))
                for i in range(frames)
            )
        )
    return buffer.getvalue()


class FakeTTS:
    name = "fake_tts"

    def __init__(self, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.calls: list[str] = []

    def speak(self, text: str, *, voice: str, speed: float) -> NarrationResult:
        self.calls.append(text)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("simulated TTS outage")
        return NarrationResult(
            data=_wav_bytes(0.4), content_type="audio/wav", model="fake-1", voice=voice
        )


class BrokenConfigTTS:
    name = "broken"

    def speak(self, text: str, *, voice: str, speed: float) -> NarrationResult:
        raise NarrationProviderConfigError("bad api key")


class RecordingTTS:
    name = "recording"

    def __init__(self) -> None:
        self.voices: list[str] = []
        self.speeds: list[float] = []

    def speak(self, text: str, *, voice: str, speed: float) -> NarrationResult:
        self.voices.append(voice)
        self.speeds.append(speed)
        return NarrationResult(
            data=_wav_bytes(0.4), content_type="audio/wav", model="fake-1", voice=voice
        )


class TestToneDelivery:
    def test_tone_resolves_voice_and_speed(self, tmp_path: Path):
        provider = RecordingTTS()
        manifest = plan_job_audio(
            _spec([2.0]),
            "One sentence only.",
            "job_tone1",
            tmp_path,
            provider=provider,
            tone="calm",
        )
        assert provider.voices == ["en-US-AvaMultilingualNeural"]
        assert provider.speeds == [pytest.approx(0.92)]
        assert manifest["tone"] == "calm"
        assert manifest["delivery_voice"] == "en-US-AvaMultilingualNeural"

    def test_non_edge_voice_setting_falls_back_to_tone(self, tmp_path: Path):
        from engine.config import get_settings

        provider = RecordingTTS()
        get_settings().narration_voice = "alloy"
        manifest = plan_job_audio(
            _spec([2.0]),
            "One sentence only.",
            "job_tone2",
            tmp_path,
            provider=provider,
            tone="energetic",
        )
        assert provider.voices == ["en-US-AndrewMultilingualNeural"]
        assert provider.speeds == [pytest.approx(1.12)]
        assert manifest["delivery_voice"] == "en-US-AndrewMultilingualNeural"

    def test_sync_summary_recorded(self, tmp_path: Path):
        manifest = plan_job_audio(
            _spec([2.0]),
            "One sentence only.",
            "job_tone3",
            tmp_path,
            provider=RecordingTTS(),
            tone="conversational",
        )
        segment = manifest["segments"][0]
        assert segment["sync"]["fitted"] is False
        assert segment["sync"]["tempo"] == 1.0
        assert manifest["sync"]["fitted_segments"] == 0
        assert segment["start_seconds"] > 0

    def test_unknown_tone_raises_value_error(self, tmp_path: Path):
        with pytest.raises(ValueError, match="Unknown narration tone"):
            plan_job_audio(
                _spec([2.0]),
                "One sentence only.",
                "job_tone4",
                tmp_path,
                provider=RecordingTTS(),
                tone="whispery",
            )


class TestPlanJobAudio:
    def test_full_production_with_narration_and_music(self, tmp_path: Path):
        provider = FakeTTS()
        manifest = plan_job_audio(
            _spec([1.0, 2.0]),
            "First sentence. Second sentence. Third one here.",
            "job_a1",
            tmp_path,
            provider=provider,
        )
        assert manifest["audio_present"] is True
        assert manifest["narration_provider"] == "fake_tts"
        validated = [s for s in manifest["segments"] if s["status"] == "validated"]
        assert len(validated) == 2
        assert validated[0]["duration_ratio"] > 0
        assert manifest["music"]["source"] == "procedural_ffmpeg"
        assert manifest["music"]["license"] == "original_generated_asset"
        assert (tmp_path / "audio" / "final_mix.wav").exists()
        assert (tmp_path / "audio" / "manifest.json").exists()
        assert manifest["captions"]["events"] > 0
        assert (tmp_path / "captions.srt").exists()
        assert (tmp_path / "captions.vtt").exists()

    def test_no_provider_skips_narration_but_keeps_music(self, tmp_path: Path):
        manifest = plan_job_audio(
            _spec([1.0]),
            "Some narration.",
            "job_a2",
            tmp_path,
            provider=None,
        )
        assert manifest["segments"][0]["status"] == "skipped"
        assert manifest["audio_present"] is True
        assert manifest["mix"]["narration_segments"] == 0
        assert manifest["captions"] is None

    def test_no_narration_no_music_means_no_audio(self, tmp_path: Path):
        manifest = plan_job_audio(
            _spec([1.0]), None, "job_a3", tmp_path, include_music=False, provider=None
        )
        assert manifest["audio_present"] is False
        assert manifest["mix"] is None
        assert manifest["music"] is None

    def test_transient_failure_recovered_on_retry(self, tmp_path: Path):
        provider = FakeTTS(fail_times=1)
        manifest = plan_job_audio(
            _spec([1.0]), "Only sentence.", "job_a4", tmp_path, provider=provider
        )
        assert manifest["segments"][0]["status"] == "validated"
        assert len(provider.calls) == 2

    def test_capability_error_is_permanent(self, tmp_path: Path):
        with pytest.raises(NarrationCapabilityError, match="bad api key"):
            plan_job_audio(
                _spec([1.0]), "Text.", "job_a5", tmp_path, provider=BrokenConfigTTS()
            )

    def test_include_captions_false(self, tmp_path: Path):
        manifest = plan_job_audio(
            _spec([1.0]),
            "Narrate this.",
            "job_a6",
            tmp_path,
            include_captions=False,
            provider=FakeTTS(),
        )
        assert manifest["captions"] is None
        assert not (tmp_path / "captions.srt").exists()

    def test_mix_duration_covers_timeline(self, tmp_path: Path):
        manifest = plan_job_audio(
            _spec([1.5]), None, "job_a7", tmp_path, provider=None
        )
        assert manifest["mix"]["duration_seconds"] == pytest.approx(1.5, abs=0.2)


    def test_scene_semantics_generate_synchronized_sfx(self, tmp_path: Path):
        spec = VideoSpec.model_validate(
            {
                "title": "Psychology",
                "width": 320,
                "height": 568,
                "fps": 30,
                "scenes": [
                    {
                        "type": "cinematic_hook",
                        "scene_id": "scene_001",
                        "duration_seconds": 1.5,
                        "headline": "Your thoughts repeat",
                    },
                    {
                        "type": "quote_insight",
                        "scene_id": "scene_002",
                        "duration_seconds": 1.5,
                        "quote": "Notice the loop.",
                    },
                ],
            }
        )
        manifest = plan_job_audio(
            spec,
            "Your mind repeats a thought. You can interrupt the loop.",
            "job_sfx",
            tmp_path,
            provider=FakeTTS(),
        )
        assert len(manifest["sound_effects"]) >= 3
        assert all(effect["status"] == "validated" for effect in manifest["sound_effects"])
        assert manifest["mix"]["sound_effects"] == len(manifest["sound_effects"])
        assert all(effect["start_seconds"] >= 0 for effect in manifest["sound_effects"])
