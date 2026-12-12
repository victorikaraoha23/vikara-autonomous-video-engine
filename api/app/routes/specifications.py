"""Preflight validation for orchestrator-authored animation specifications."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from api.app.dependencies.auth import require_api_key
from engine.animation.scene_spec import VideoSpec

router = APIRouter()


@router.post("/specifications/validate")
def validate_specification(
    spec: VideoSpec,
    _: None = Depends(require_api_key),
) -> dict:
    """Validate a complete renderable spec without creating a render job."""
    duration = sum(scene.duration_seconds for scene in spec.scenes)
    scene_types = [scene.type for scene in spec.scenes]
    return {
        "valid": True,
        "contract": {
            "name": "OpenMontage Animation Specification",
            "version": "1",
        },
        "summary": {
            "title": spec.title,
            "scene_count": len(spec.scenes),
            "duration_seconds": round(duration, 3),
            "estimated_frames": round(duration * spec.fps),
            "width": spec.width,
            "height": spec.height,
            "fps": spec.fps,
            "scene_types": scene_types,
        },
        "normalized_spec": spec.model_dump(mode="json"),
    }
