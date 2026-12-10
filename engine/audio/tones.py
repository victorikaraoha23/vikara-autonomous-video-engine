"""Narration tone presets: one place to set the voice and pace of a video.

A tone bundles a verified edge-tts voice with a playback multiplier. The
resolved delivery (voice, speed) is what the audio stage actually voices
segments with; explicit edge-voice settings still win over the preset voice,
and an explicit non-default narration_speed still wins over the preset pace.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NarrationTone:
    name: str
    voice: str
    speed: float
    description: str


NARRATION_TONES: dict[str, NarrationTone] = {
    "conversational": NarrationTone(
        "conversational",
        "en-US-AndrewMultilingualNeural",
        1.0,
        "Natural, friendly explainer voice at normal pace",
    ),
    "energetic": NarrationTone(
        "energetic",
        "en-US-AndrewMultilingualNeural",
        1.12,
        "Punchy short-form energy, slightly faster",
    ),
    "calm": NarrationTone(
        "calm",
        "en-US-AvaMultilingualNeural",
        0.92,
        "Soft, reassuring pacing",
    ),
    "documentary": NarrationTone(
        "documentary",
        "en-US-BrianMultilingualNeural",
        0.96,
        "Measured, authoritative delivery",
    ),
    "dramatic": NarrationTone(
        "dramatic",
        "en-US-AndrewMultilingualNeural",
        0.88,
        "Slow and weighty, for heavy reveals",
    ),
    "friendly": NarrationTone(
        "friendly",
        "en-US-EmmaMultilingualNeural",
        1.02,
        "Warm, approachable delivery",
    ),
}

DEFAULT_TONE = "conversational"


def resolve_tone(name: str) -> NarrationTone:
    tone = NARRATION_TONES.get(name)
    if tone is None:
        raise ValueError(
            f"Unknown narration tone: {name!r}. Available: {sorted(NARRATION_TONES)}"
        )
    return tone


def resolve_narration_delivery(
    tone_name: str, voice_setting: str | None, speed_setting: float | None
) -> tuple[str, float]:
    """Resolve the effective (voice, speed) from a tone plus settings overrides."""
    tone = resolve_tone(tone_name)
    voice = voice_setting if voice_setting and "Neural" in voice_setting else tone.voice
    speed = speed_setting if speed_setting and speed_setting != 1.0 else tone.speed
    return voice, speed
