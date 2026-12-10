"""Audio production: narration, music, mixing, and captions."""

from engine.audio.production import (
    AudioError,
    NarrationCapabilityError,
    plan_job_audio,
)
from engine.audio.tts import (
    NarrationProvider,
    NarrationProviderConfigError,
    NarrationProviderError,
    build_narration_provider,
)

__all__ = [
    "AudioError",
    "NarrationCapabilityError",
    "NarrationProvider",
    "NarrationProviderConfigError",
    "NarrationProviderError",
    "build_narration_provider",
    "plan_job_audio",
]
