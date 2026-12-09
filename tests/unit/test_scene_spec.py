from __future__ import annotations

import pytest
from pydantic import ValidationError

from engine.animation.scene_spec import BlenderScene, VideoSpec


def _typography(**overrides) -> dict:
    data = {
        "type": "remotion_typography",
        "scene_id": "scene_001",
        "duration_seconds": 2.0,
        "title": "Hello world",
    }
    data.update(overrides)
    return data


def _blender(**overrides) -> dict:
    data = {
        "type": "blender_3d",
        "scene_id": "scene_002",
        "duration_seconds": 2.0,
        "visual_goal": "a spinning object",
        "objects": [{"asset_id": "obj1", "geometry": "icosphere"}],
    }
    data.update(overrides)
    return data


def _spec(scenes: list[dict], **overrides) -> dict:
    data = {"title": "t", "width": 1080, "height": 1920, "fps": 30, "scenes": scenes}
    data.update(overrides)
    return data


def test_valid_spec_with_mixed_scenes():
    spec = VideoSpec.model_validate(_spec([_typography(), _blender()]))
    assert spec.scenes[0].type == "remotion_typography"
    assert spec.scenes[1].type == "blender_3d"
    assert spec.spec_version == "1"


def test_rejects_unsupported_fps():
    with pytest.raises(ValidationError):
        VideoSpec.model_validate(_spec([_typography()], fps=90))


def test_rejects_odd_dimension():
    with pytest.raises(ValidationError):
        VideoSpec.model_validate(_spec([_typography()], width=1079))


def test_rejects_out_of_range_dimension():
    with pytest.raises(ValidationError):
        VideoSpec.model_validate(_spec([_typography()], height=8192))


def test_rejects_empty_scene_list():
    with pytest.raises(ValidationError):
        VideoSpec.model_validate(_spec([]))


def test_rejects_unknown_scene_type():
    bad = _spec([{"type": "hologram", "scene_id": "scene_009", "duration_seconds": 1}])
    with pytest.raises(ValidationError):
        VideoSpec.model_validate(bad)


def test_rejects_bad_dolly_distances():
    with pytest.raises(ValidationError):
        BlenderScene.model_validate(
            _blender(camera={"movement": "dolly_in", "start_distance": 5.0, "end_distance": 8.0})
        )


def test_rejects_scene_id_format():
    with pytest.raises(ValidationError):
        VideoSpec.model_validate(_spec([_typography(scene_id="bad id!")]))


def test_rejects_bad_color():
    with pytest.raises(ValidationError):
        BlenderScene.model_validate(_blender(objects=[{"asset_id": "o", "color": "red"}]))
