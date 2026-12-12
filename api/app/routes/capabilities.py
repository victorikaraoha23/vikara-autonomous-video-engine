"""Machine-readable description of the renderer contract exposed to orchestrators."""

from __future__ import annotations

from typing import get_args

from fastapi import APIRouter, Depends

from api.app.dependencies.auth import require_api_key
from engine.animation.families import (
    AUDIO_EVENT_NAMES,
    CAMERA_MOVEMENTS,
    CharacterSpec,
    DocumentaryFigure,
    TRANSITION_NAMES,
)
from engine.animation.scene_spec import (
    MAX_SCENES,
    MAX_SCENE_DURATION_SECONDS,
    MAX_TOTAL_DURATION_SECONDS,
    SUPPORTED_FPS,
    Scene,
)

router = APIRouter()


def _literal_values(model: type, field_name: str) -> list[str]:
    """Return the declared Literal vocabulary for a validated model field."""
    return list(get_args(model.model_fields[field_name].annotation))


def _scene_types() -> list[type]:
    return list(get_args(Scene))


@router.get("/capabilities")
def get_capabilities(_: None = Depends(require_api_key)) -> dict:
    """Return supported specification limits and renderer vocabularies.

    This endpoint is generated from the same Pydantic models used to validate
    jobs, preventing the orchestrator's capability list from drifting away
    from the actual renderer contract.
    """
    scenes = []
    for model in _scene_types():
        scene_type = model.model_fields["type"].default
        scenes.append(
            {
                "type": scene_type,
                "description": (model.__doc__ or "").strip().splitlines()[0],
            }
        )

    return {
        "contract": {
            "name": "OpenMontage Animation Specification",
            "version": "1",
            "wire_format": "VideoSpec",
            "compatibility": "Additive optional fields only within version 1.",
        },
        "limits": {
            "max_scenes": MAX_SCENES,
            "max_scene_duration_seconds": MAX_SCENE_DURATION_SECONDS,
            "max_total_duration_seconds": MAX_TOTAL_DURATION_SECONDS,
            "supported_fps": sorted(SUPPORTED_FPS),
            "min_dimension": 64,
            "max_dimension": 4096,
            "dimensions_must_be_even": True,
        },
        "scene_types": scenes,
        "characters": {
            "styles": ["flat_cartoon", "stickman"],
            "actions": _literal_values(CharacterSpec, "action"),
            "poses": _literal_values(CharacterSpec, "pose"),
            "stage_positions": _literal_values(CharacterSpec, "stage_position"),
            "max_ensemble_size": 3,
            "timed_action_tracks": True,
            "max_action_cues_per_character": 12,
            "action_cue_transition_seconds": {"min": 0.0, "max": 0.75, "default": 0.18},
            "prop_interactions": {
                "supported": ["phone"],
                "hands": ["right"],
                "phases": ["rest", "grasp", "hold", "release"],
                "timing": "normalized_scene_progress",
                "max_per_character": 1,
            },
        },
        "documentary_figures": {
            "actions": _literal_values(DocumentaryFigure, "action"),
            "poses": _literal_values(DocumentaryFigure, "pose"),
            "garments": _literal_values(DocumentaryFigure, "garment"),
            "max_figures": 5,
        },
        "transitions": list(get_args(TRANSITION_NAMES)),
        "camera_movements": list(get_args(CAMERA_MOVEMENTS)),
        "audio_events": list(get_args(AUDIO_EVENT_NAMES)),
        "blender_templates": [
            "abstract_object_animation",
            "thought_loop",
            "neural_network",
            "maze",
            "time_perception",
        ],
        "execution": {
            "remotion_scene_types": sorted(
                model.model_fields["type"].default
                for model in _scene_types()
                if model.model_fields["type"].default != "blender_3d"
            ),
            "blender_is_selective": True,
            "arbitrary_source_execution": False,
        },
    }
