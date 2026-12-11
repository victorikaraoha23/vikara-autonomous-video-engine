"""Shared test helpers: a scripted fake provider and valid plan fixtures."""

from __future__ import annotations

import json

from engine.director.providers import ProviderResponse


class FakeProvider:
    """Scripted TextProvider that records every call and replays responses."""

    name = "fake"
    model = "fake-1"

    def __init__(self, responses: list) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, prompt: str) -> ProviderResponse:
        self.calls.append((system, prompt))
        if not self._responses:
            raise AssertionError("FakeProvider ran out of scripted responses")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return ProviderResponse(
            text=item, provider=self.name, model=self.model,
            usage={"total_tokens": 42},
        )


def valid_plan(**overrides) -> dict:
    plan = {
        "title": "The Clock and the Black Hole",
        "brief": "A short explainer about time dilation near massive objects.",
        "audience": "Curious general audience",
        "narration_script": "Time behaves differently near a black hole.",
        "spec": {
            "spec_version": "1",
            "title": "Time Dilation",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 2.0,
                    "title": "Time bends.",
                    "background": "dark",
                    "animation": "fade_up",
                    "shot": {
                        "intent": "Open on the fragile idea of time itself.",
                        "shot_type": "medium",
                        "camera_movement": "static",
                    },
                },
                {
                    "type": "blender_3d",
                    "scene_id": "scene_002",
                    "duration_seconds": 3.0,
                    "shot": {
                        "intent": "A clock drifts helplessly toward the horizon.",
                        "shot_type": "wide",
                        "camera_movement": "drift",
                    },
                    "template": "abstract_object_animation",
                    "visual_goal": "A clock drifting toward a black hole.",
                    "objects": [
                        {
                            "asset_id": "clock",
                            "geometry": "torus_knot",
                            "position": [0.0, 0.0, 0.0],
                            "scale": 1.0,
                            "color": "#df1377",
                            "spin": "clockwise",
                        }
                    ],
                    "camera": {
                        "movement": "dolly_in",
                        "start_distance": 8.0,
                        "end_distance": 5.0,
                    },
                    "lighting": {
                        "preset": "cinematic_dark",
                        "key_light_energy": 1000.0,
                    },
                    "render": {"engine": "BLENDER_WORKBENCH", "samples": 1},
                },
            ],
        },
    }
    for key, value in overrides.items():
        plan[key] = value
    return plan


def plan_text(**overrides) -> str:
    return json.dumps(valid_plan(**overrides))
