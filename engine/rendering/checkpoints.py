from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

from engine.animation.scene_spec import BlenderScene, TypographyScene


class PipelineCheckpoint(Protocol):
    """Checkpoint hooks the pipeline calls between scenes."""

    def should_cancel(self) -> bool: ...

    def completed_scene(self, scene_id: str, input_hash: str) -> Path | None: ...

    def record_scene(
        self, scene_id: str, input_hash: str, renderer: str, output_file: str
    ) -> None: ...

    def record_scene_failure(self, scene_id: str, error: str) -> None: ...


class JobCancelled(Exception):
    """Raised when cancellation was requested before or during a scene render."""


def scene_input_hash(scene: TypographyScene | BlenderScene, meta: dict) -> str:
    payload = {
        "scene": scene.model_dump(),
        "width": meta["width"],
        "height": meta["height"],
        "fps": meta["fps"],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()
