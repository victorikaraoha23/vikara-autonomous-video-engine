"""Narration tone preset tests."""

from __future__ import annotations

import pytest

from engine.audio.tones import (
    DEFAULT_TONE,
    NARRATION_TONES,
    NarrationTone,
    resolve_narration_delivery,
    resolve_tone,
)


class TestResolveTone:
    def test_default_tone_exists(self):
        resolve_tone(DEFAULT_TONE)

    def test_every_preset_is_wellformed(self):
        for name, tone in NARRATION_TONES.items():
            assert tone.name == name
            assert tone.voice.endswith("Neural")
            assert 0.5 <= tone.speed <= 2.0
            assert tone.description

    def test_unknown_tone_raises(self):
        with pytest.raises(ValueError, match="Unknown narration tone"):
            resolve_tone("whispery")

    def test_presets_are_unique_in_voice_or_pace(self):
        combos = {(tone.voice, tone.speed) for tone in NARRATION_TONES.values()}
        assert len(combos) >= len(NARRATION_TONES) - 2


class TestResolveNarrationDelivery:
    def test_tone_defaults_apply(self):
        voice, speed = resolve_narration_delivery("calm", None, None)
        assert voice == "en-US-AvaMultilingualNeural"
        assert speed == pytest.approx(0.92)

    def test_explicit_edge_voice_wins(self):
        voice, _ = resolve_narration_delivery(
            "calm", "en-US-GuyNeural", None
        )
        assert voice == "en-US-GuyNeural"

    def test_non_edge_voice_falls_back_to_tone(self):
        voice, _ = resolve_narration_delivery("energetic", "alloy", None)
        assert voice == "en-US-AndrewMultilingualNeural"

    def test_explicit_speed_wins_over_tone(self):
        _, speed = resolve_narration_delivery("calm", None, 1.5)
        assert speed == pytest.approx(1.5)

    def test_default_speed_yields_tone_pace(self):
        _, speed = resolve_narration_delivery("energetic", None, 1.0)
        assert speed == pytest.approx(1.12)

    def test_unknown_tone_propagates(self):
        with pytest.raises(ValueError):
            resolve_narration_delivery("nope", None, None)
