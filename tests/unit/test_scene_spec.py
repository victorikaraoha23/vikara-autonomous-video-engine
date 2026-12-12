from __future__ import annotations

from typing import get_args

import pytest
from pydantic import ValidationError

from engine.animation.families import CharacterSpec, FALLBACK_FAMILY_NAMES
from engine.animation.scene_spec import FALLBACK_SCENE_TYPES, BlenderScene, VideoSpec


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
        BlenderScene.model_validate(_blender(objects=[{"asset_id": "o", "color_role": "hot_pink"}]))



def test_legacy_raw_blender_colors_do_not_override_brand_roles():
    scene = BlenderScene.model_validate(
        _blender(
            background_color="#ff0000",
            objects=[{"asset_id": "o", "color": "#00ff00"}],
        )
    )
    assert scene.background_role == "background_base"
    assert scene.objects[0].color_role == "accent_primary"
    assert scene.background_color == "#ff0000"
    assert scene.objects[0].color == "#00ff00"


@pytest.mark.parametrize(
    "template",
    ["abstract_object_animation", "thought_loop", "neural_network", "maze", "time_perception"],
)
def test_accepts_trusted_blender_hero_templates(template):
    scene = BlenderScene.model_validate(_blender(template=template))
    assert scene.template == template


def test_fallback_family_registry_matches_fallback_scene_types():
    scene_types = {
        get_args(model.model_fields["type"].annotation)[0]
        for model in FALLBACK_SCENE_TYPES.__args__
    }
    family_names = set(get_args(FALLBACK_FAMILY_NAMES))
    assert scene_types == family_names


@pytest.mark.parametrize("fallback_type", ["character_scene", "environment_scene"])
def test_blender_fallback_accepts_every_declared_family(fallback_type):
    scene = BlenderScene.model_validate(
        _blender(fallback_family=fallback_type)
    )
    assert scene.fallback_family == fallback_type



def test_character_action_track_accepts_ordered_timed_cues():
    character = CharacterSpec.model_validate(
        {
            "style": "stickman",
            "action": "idle",
            "action_track": [
                {"at": 0.2, "action": "reaching", "pose": "sitting"},
                {"at": 0.55, "action": "thinking", "transition_seconds": 0.24},
                {"at": 0.8, "action": "hesitating"},
            ],
        }
    )
    assert [cue.at for cue in character.action_track] == [0.2, 0.55, 0.8]
    assert character.action_track[1].transition_seconds == 0.24


@pytest.mark.parametrize(
    "track",
    [
        [{"at": 0.5, "action": "reaching"}, {"at": 0.5, "action": "thinking"}],
        [{"at": 0.7, "action": "reaching"}, {"at": 0.4, "action": "thinking"}],
    ],
)
def test_character_action_track_rejects_duplicate_or_unsorted_cues(track):
    with pytest.raises(ValidationError):
        CharacterSpec.model_validate({"action_track": track})


def test_character_action_track_rejects_unsupported_action_and_excess_cues():
    with pytest.raises(ValidationError):
        CharacterSpec.model_validate(
            {"action_track": [{"at": 0.2, "action": "teleporting"}]}
        )
    with pytest.raises(ValidationError):
        CharacterSpec.model_validate(
            {"action_track": [{"at": index / 13, "action": "idle"} for index in range(13)]}
        )



def test_character_phone_interaction_accepts_valid_timing():
    character = CharacterSpec.model_validate(
        {
            "style": "stickman",
            "prop_interaction": {
                "prop": "phone",
                "hand": "right",
                "grasp_at": 0.35,
                "release_at": 0.72,
                "transition_seconds": 0.2,
            },
        }
    )
    assert character.prop_interaction.grasp_at == 0.35
    assert character.prop_interaction.release_at == 0.72


@pytest.mark.parametrize(
    "interaction",
    [
        {"grasp_at": 0.8, "release_at": 0.4},
        {"grasp_at": 0.3, "release_at": 0.4, "transition_seconds": 0.2},
        {"grasp_at": 0.3, "release_at": 0.9, "transition_seconds": 0.2},
    ],
)
def test_character_phone_interaction_rejects_invalid_timing(interaction):
    with pytest.raises(ValidationError):
        CharacterSpec.model_validate(
            {"style": "stickman", "prop_interaction": interaction}
        )


def test_character_phone_interaction_requires_stickman():
    with pytest.raises(ValidationError, match="requires a stickman"):
        CharacterSpec.model_validate(
            {
                "style": "flat_cartoon",
                "prop_interaction": {
                    "grasp_at": 0.3,
                    "release_at": 0.8,
                },
            }
        )
