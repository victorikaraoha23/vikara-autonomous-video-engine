"""Scene-family schema tests: validation, graph rules, back-compat, dispatch."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from engine.animation.families import (
    CharacterScene,
    CinematicHookScene,
    ConceptDiagramScene,
    DocumentaryVignetteScene,
    EnvironmentScene,
    InfographicScene,
    KineticTypeScene,
    ProcessFlowScene,
)
from engine.director.storyboard import ProductionPlan
from engine.animation.scene_spec import Scene, VideoSpec
from engine.rendering.remotion_renderer import composition_for


def documentary_vignette(**overrides) -> dict:
    payload = {
        "type": "documentary_vignette",
        "scene_id": "scene_030",
        "duration_seconds": 6.0,
        "keyword_label": "CHILDHOOD 50,000 YEARS AGO",
        "environment": "field",
        "figures": [
            {"action": "walking", "pose": "standing", "garment": "hide"},
            {"action": "idle", "pose": "standing", "garment": "hide"},
        ],
        "props": ["fire"],
    }
    payload.update(overrides)
    return payload


def hook(**overrides) -> dict:
    payload = {
        "type": "cinematic_hook",
        "scene_id": "scene_010",
        "duration_seconds": 3.0,
        "headline": "Your brain predicts everything you see.",
    }
    payload.update(overrides)
    return payload


def test_cinematic_hook_validates() -> None:
    scene = CinematicHookScene.model_validate(hook())
    assert scene.motif == "particles"
    assert scene.transition_in == "cut"


def test_cinematic_hook_rejects_bad_transition() -> None:
    with pytest.raises(ValidationError):
        CinematicHookScene.model_validate(hook(transition_in="explosion"))


def test_kinetic_type_emphasis_must_be_in_phrase() -> None:
    scene = KineticTypeScene.model_validate(
        {
            "type": "kinetic_type",
            "scene_id": "scene_011",
            "duration_seconds": 2.5,
            "phrase": "Overthinking is your brain trying to protect you",
            "emphasis": ["Overthinking", "protect"],
        }
    )
    assert scene.emphasis == ["Overthinking", "protect"]


def test_kinetic_type_rejects_missing_emphasis_word() -> None:
    with pytest.raises(ValidationError, match="does not appear"):
        KineticTypeScene.model_validate(
            {
                "type": "kinetic_type",
                "scene_id": "scene_011",
                "duration_seconds": 2.5,
                "phrase": "Overthinking is exhausting",
                "emphasis": ["calm"],
            }
        )


def test_kinetic_type_rejects_duplicate_emphasis() -> None:
    with pytest.raises(ValidationError, match="unique"):
        KineticTypeScene.model_validate(
            {
                "type": "kinetic_type",
                "scene_id": "scene_011",
                "duration_seconds": 2.5,
                "phrase": "Thoughts spiral outward",
                "emphasis": ["Thoughts", "thoughts"],
            }
        )


def diagram_payload(**overrides) -> dict:
    payload = {
        "type": "concept_diagram",
        "scene_id": "scene_012",
        "duration_seconds": 4.0,
        "nodes": [
            {"id": "thought", "label": "One thought", "role": "primary"},
            {"id": "worry", "label": "Worry", "role": "tension"},
            {"id": "cycle", "label": "Loop", "role": "insight"},
        ],
        "edges": [
            {"from_node": "thought", "to_node": "worry"},
            {"from_node": "worry", "to_node": "cycle"},
        ],
    }
    payload.update(overrides)
    return payload


def test_concept_diagram_validates() -> None:
    scene = ConceptDiagramScene.model_validate(diagram_payload())
    assert scene.layout == "horizontal_flow"


@pytest.mark.parametrize(
    "mutation, match",
    [
        ({"edges": [{"from_node": "thought", "to_node": "thought"}]}, "distinct"),
        ({"edges": [{"from_node": "thought", "to_node": "missing"}]}, "unknown nodes"),
        ({"nodes": [{"id": "a", "label": "A"}, {"id": "a", "label": "A2"}]}, "unique"),
    ],
)
def test_concept_diagram_graph_rules(mutation: dict, match: str) -> None:
    payload = diagram_payload(**mutation)
    with pytest.raises(ValidationError, match=match):
        ConceptDiagramScene.model_validate(payload)


def test_process_flow_rejects_blank_steps() -> None:
    with pytest.raises(ValidationError):
        ProcessFlowScene.model_validate(
            {
                "type": "process_flow",
                "scene_id": "scene_013",
                "duration_seconds": 4.0,
                "steps": ["Notice", "  "],
            }
        )


def test_infographic_rejects_duplicate_labels() -> None:
    with pytest.raises(ValidationError, match="unique"):
        InfographicScene.model_validate(
            {
                "type": "infographic",
                "scene_id": "scene_014",
                "duration_seconds": 3.0,
                "metrics": [
                    {"label": "Stress", "value": "68%"},
                    {"label": "Stress", "value": "70%"},
                ],
            }
        )


def test_legacy_typography_spec_still_validates() -> None:
    spec = VideoSpec.model_validate(
        {
            "spec_version": "1",
            "title": "Legacy",
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 3,
                    "title": "Still works",
                }
            ],
        }
    )
    assert isinstance(spec.scenes[0], Scene)


def test_mixed_family_spec_validates() -> None:
    spec = VideoSpec.model_validate(
        {
            "spec_version": "1",
            "title": "Mixed",
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "scenes": [
                hook(),
                {
                    "type": "quote_insight",
                    "scene_id": "scene_020",
                    "duration_seconds": 3,
                    "quote": "You are not your thoughts.",
                    "kind": "insight",
                    "transition_in": "mask_reveal",
                },
            ],
        }
    )
    assert [scene.type for scene in spec.scenes] == ["cinematic_hook", "quote_insight"]


def test_composition_mapping() -> None:
    typography = VideoSpec.model_validate(
        {
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "scenes": [{"type": "remotion_typography", "scene_id": "scene_001", "duration_seconds": 2, "title": "T"}],
        }
    ).scenes[0]
    family = VideoSpec.model_validate(
        {"width": 1080, "height": 1920, "fps": 30, "scenes": [hook()]}
    ).scenes[0]
    assert composition_for(typography) == "SceneClip"
    assert composition_for(family) == "FamilyScene"


def test_composition_mapping_rejects_blender() -> None:
    blender = VideoSpec.model_validate(
        {
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "scenes": [
                {
                    "type": "blender_3d",
                    "scene_id": "scene_030",
                    "duration_seconds": 2,
                    "visual_goal": "A floating torus knot",
                    "objects": [{"asset_id": "knot"}],
                }
            ],
        }
    ).scenes[0]
    with pytest.raises(ValueError, match="not a Remotion scene"):
        composition_for(blender)


def character_scene(**overrides) -> dict:
    payload = {
        "type": "character_scene",
        "scene_id": "scene_020",
        "duration_seconds": 4.0,
        "character": {
            "archetype": "shadow",
            "pose": "standing",
            "action": "hesitating",
            "accent_role": "semantic_tension",
        },
        "environment": {
            "kind": "corridor",
            "motion": "looping",
            "intensity": 0.8,
        },
        "prop": "door",
        "label": "Every doorway is another version of tonight.",
    }
    payload.update(overrides)
    return payload


def environment_scene(**overrides) -> dict:
    payload = {
        "type": "environment_scene",
        "scene_id": "scene_021",
        "duration_seconds": 3.5,
        "environment": {
            "kind": "maze",
            "motion": "expanding",
            "intensity": 0.6,
        },
        "label": "The maze grows with every answer.",
    }
    payload.update(overrides)
    return payload


class TestCharacterScene:
    def test_validates(self) -> None:
        scene = CharacterScene.model_validate(character_scene())
        assert scene.character.archetype == "shadow"
        assert scene.character.action == "hesitating"
        assert scene.character.style == "flat_cartoon"
        assert scene.environment is not None
        assert scene.environment.kind == "corridor"
        assert scene.prop == "door"

    @pytest.mark.parametrize(
        "action",
        [
            "idle",
            "walking",
            "running",
            "hesitating",
            "reaching",
            "turning",
            "pointing",
            "presenting",
            "thinking",
            "celebrating",
        ],
    )
    def test_action_vocabulary(self, action: str) -> None:
        payload = character_scene()
        payload["character"]["action"] = action
        scene = CharacterScene.model_validate(payload)
        assert scene.character.action == action

    @pytest.mark.parametrize("style", ["flat_cartoon", "stickman"])
    def test_style_vocabulary(self, style: str) -> None:
        payload = character_scene()
        payload["character"]["style"] = style
        scene = CharacterScene.model_validate(payload)
        assert scene.character.style == style

    def test_rejects_unknown_style_and_action(self) -> None:
        payload = character_scene()
        payload["character"]["style"] = "sketchy"
        with pytest.raises(ValueError):
            CharacterScene.model_validate(payload)
        payload = character_scene()
        payload["character"]["action"] = "backflipping"
        with pytest.raises(ValueError):
            CharacterScene.model_validate(payload)

    def test_phone_interaction_is_valid_for_single_stickman(self) -> None:
        payload = character_scene()
        payload["character"]["style"] = "stickman"
        payload["character"]["prop_interaction"] = {
            "prop": "phone",
            "hand": "right",
            "grasp_at": 0.3,
            "release_at": 0.75,
            "transition_seconds": 0.2,
        }
        scene = CharacterScene.model_validate(payload)
        assert scene.character.prop_interaction is not None

    def test_phone_interaction_rejects_ensemble_scenes(self) -> None:
        payload = character_scene(
            characters=[
                {
                    "style": "stickman",
                    "stage_position": "left",
                    "prop_interaction": {
                        "grasp_at": 0.3,
                        "release_at": 0.75,
                        "transition_seconds": 0.2,
                    },
                },
                {"style": "stickman", "stage_position": "right"},
            ]
        )
        with pytest.raises(ValidationError, match="single character scene"):
            CharacterScene.model_validate(payload)

    def test_ensemble_with_unique_stage_positions(self) -> None:
        payload = character_scene(
            characters=[
                {"stage_position": "left", "action": "pointing"},
                {"stage_position": "right", "action": "hesitating"},
            ]
        )
        scene = CharacterScene.model_validate(payload)
        assert scene.characters is not None
        assert [spec.stage_position for spec in scene.characters] == ["left", "right"]

    def test_ensemble_rejects_duplicate_stage_positions(self) -> None:
        payload = character_scene(
            characters=[
                {"stage_position": "left"},
                {"stage_position": "left"},
            ]
        )
        with pytest.raises(ValueError, match="unique stage positions"):
            CharacterScene.model_validate(payload)

    def test_ensemble_rejects_more_than_three_characters(self) -> None:
        payload = character_scene(
            characters=[
                {"stage_position": "left"},
                {"stage_position": "center"},
                {"stage_position": "right"},
                {"stage_position": "right"},
            ]
        )
        with pytest.raises(ValueError):
            CharacterScene.model_validate(payload)

    def test_speech_bubble_validates(self) -> None:
        payload = character_scene(speech_bubble="Not again.")
        scene = CharacterScene.model_validate(payload)
        assert scene.speech_bubble == "Not again."

    def test_speech_bubble_rejects_over_length(self) -> None:
        payload = character_scene(speech_bubble="x" * 81)
        with pytest.raises(ValueError):
            CharacterScene.model_validate(payload)

    def test_stage_position_vocabulary(self) -> None:
        for position in ("left", "center", "right"):
            payload = character_scene()
            payload["character"]["stage_position"] = position
            scene = CharacterScene.model_validate(payload)
            assert scene.character.stage_position == position
        scene = CharacterScene.model_validate(
            {"scene_id": "scene_020", "duration_seconds": 3.0}
        )
        assert scene.character.stage_position == "center"

    def test_accented_flags_the_one_figure(self) -> None:
        payload = character_scene()
        payload["character"]["accented"] = True
        scene = CharacterScene.model_validate(payload)
        assert scene.character.accented is True
        scene = CharacterScene.model_validate(
            character_scene(
                characters=[
                    {"stage_position": "left", "accented": True},
                    {"stage_position": "right"},
                ]
            )
        )
        assert scene.characters[0].accented is True

    def test_rejects_two_accented_figures(self) -> None:
        with pytest.raises(ValueError, match="one accent"):
            CharacterScene.model_validate(
                character_scene(
                    characters=[
                        {"stage_position": "left", "accented": True},
                        {"stage_position": "right", "accented": True},
                    ]
                )
            )

    def test_staging_moves_default_off(self) -> None:
        scene = CharacterScene.model_validate(
            {"scene_id": "scene_020", "duration_seconds": 3.0}
        )
        assert scene.system_line is False
        assert scene.joined_hands is False
        assert scene.accent_pulse is False

    def test_joined_hands_needs_two_stickman_figures(self) -> None:
        with pytest.raises(ValueError, match="at least two"):
            CharacterScene.model_validate(character_scene(joined_hands=True))
        with pytest.raises(ValueError, match="stickman"):
            CharacterScene.model_validate(
                character_scene(
                    characters=[
                        {"stage_position": "left"},
                        {"stage_position": "right"},
                    ],
                    joined_hands=True,
                )
            )
        scene = CharacterScene.model_validate(
            character_scene(
                characters=[
                    {"stage_position": "left", "style": "stickman"},
                    {"stage_position": "right", "style": "stickman"},
                ],
                joined_hands=True,
            )
        )
        assert scene.joined_hands is True

    def test_accent_pulse_requires_system_line(self) -> None:
        with pytest.raises(ValueError, match="system_line"):
            CharacterScene.model_validate(character_scene(accent_pulse=True))
        scene = CharacterScene.model_validate(
            character_scene(system_line=True, accent_pulse=True)
        )
        assert scene.accent_pulse is True

    def test_defaults(self) -> None:
        scene = CharacterScene.model_validate(
            {"scene_id": "scene_020", "duration_seconds": 3.0}
        )
        assert scene.character.archetype == "figure"
        assert scene.character.action == "idle"
        assert scene.environment is None
        assert scene.prop == "none"

    @pytest.mark.parametrize(
        "field, value",
        [
            ("archetype", "robot"),
            ("pose", "floating"),
            ("action", "flying"),
            ("accent_role", "#ff0000"),
        ],
    )
    def test_invalid_character_values_rejected(self, field: str, value: str) -> None:
        payload = character_scene()
        payload["character"][field] = value
        with pytest.raises(ValidationError):
            CharacterScene.model_validate(payload)

    @pytest.mark.parametrize(
        "field, value",
        [("kind", "city"), ("motion", "shaking"), ("intensity", 1.5)],
    )
    def test_invalid_environment_values_rejected(self, field: str, value) -> None:
        payload = character_scene()
        payload["environment"][field] = value
        with pytest.raises(ValidationError):
            CharacterScene.model_validate(payload)

    def test_invalid_prop_rejected(self) -> None:
        with pytest.raises(ValidationError):
            CharacterScene.model_validate(character_scene(prop="puzzle"))

    def test_dispatches_to_family_scene(self) -> None:
        assert composition_for(CharacterScene.model_validate(character_scene())) == "FamilyScene"

    def test_streak_rule_applies(self) -> None:
        scenes = [
            character_scene(scene_id=f"scene_{index:03d}") for index in range(1, 4)
        ]
        with pytest.raises(ValidationError, match="consecutive"):
            ProductionPlan.model_validate(
                {
                    "title": "t",
                    "brief": "b",
                    "narration_script": "s",
                    "spec": {
                        "width": 320,
                        "height": 568,
                        "fps": 30,
                        "scenes": scenes,
                    },
                }
            )


class TestEnvironmentScene:
    def test_validates(self) -> None:
        scene = EnvironmentScene.model_validate(environment_scene())
        assert scene.environment.kind == "maze"
        assert scene.environment.motion == "expanding"

    def test_environment_required_defaults_apply(self) -> None:
        scene = EnvironmentScene.model_validate(
            {"scene_id": "scene_021", "duration_seconds": 3.0}
        )
        assert scene.environment.kind == "abstract"

    def test_invalid_kind_rejected(self) -> None:
        payload = environment_scene()
        payload["environment"]["kind"] = "city"
        with pytest.raises(ValidationError):
            EnvironmentScene.model_validate(payload)

    def test_dispatches_to_family_scene(self) -> None:
        assert composition_for(EnvironmentScene.model_validate(environment_scene())) == "FamilyScene"

class TestDocumentaryVignetteScene:
    def test_validates(self) -> None:
        scene = DocumentaryVignetteScene.model_validate(documentary_vignette())
        assert scene.keyword_label == "CHILDHOOD 50,000 YEARS AGO"
        assert scene.environment == "field"
        assert scene.figures[0].garment == "hide"
        assert scene.props == ["fire"]

    def test_defaults(self) -> None:
        scene = DocumentaryVignetteScene.model_validate(
            {
                "scene_id": "scene_031",
                "duration_seconds": 6.0,
                "keyword_label": "THE FIRST TOOLS",
                "figures": [{"action": "idle"}],
            }
        )
        assert scene.environment == "field"
        assert scene.props == []
        assert scene.figures[0].pose == "standing"
        assert scene.figures[0].garment == "hide"
        assert scene.label is None

    def test_keyword_label_must_be_uppercase(self) -> None:
        with pytest.raises(ValidationError):
            DocumentaryVignetteScene.model_validate(documentary_vignette(keyword_label="childhood"))

    @pytest.mark.parametrize("environment", ["field", "forest", "camp", "cave", "winter", "river"])
    def test_environment_vocabulary(self, environment: str) -> None:
        scene = DocumentaryVignetteScene.model_validate(documentary_vignette(environment=environment))
        assert scene.environment == environment

    def test_unknown_environment_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DocumentaryVignetteScene.model_validate(documentary_vignette(environment="city"))

    @pytest.mark.parametrize("action", ["idle", "walking", "running", "reaching", "pointing", "celebrating"])
    def test_figure_action_vocabulary(self, action: str) -> None:
        payload = documentary_vignette()
        payload["figures"] = [{"action": action}]
        assert DocumentaryVignetteScene.model_validate(payload).figures[0].action == action

    def test_unknown_figure_action_rejected(self) -> None:
        payload = documentary_vignette()
        payload["figures"] = [{"action": "flying"}]
        with pytest.raises(ValidationError):
            DocumentaryVignetteScene.model_validate(payload)

    def test_rejects_zero_figures(self) -> None:
        with pytest.raises(ValidationError):
            DocumentaryVignetteScene.model_validate(documentary_vignette(figures=[]))

    def test_rejects_more_than_five_figures(self) -> None:
        figures = [{"action": "idle"} for _ in range(6)]
        with pytest.raises(ValidationError):
            DocumentaryVignetteScene.model_validate(documentary_vignette(figures=figures))

    def test_props_vocabulary(self) -> None:
        scene = DocumentaryVignetteScene.model_validate(
            documentary_vignette(props=["fire", "tent", "basket", "rock"])
        )
        assert len(scene.props) == 4

    def test_unknown_prop_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DocumentaryVignetteScene.model_validate(documentary_vignette(props=["lamp"]))

    def test_dispatches_to_documentary_composition(self) -> None:
        scene = DocumentaryVignetteScene.model_validate(documentary_vignette())
        assert composition_for(scene) == "DocumentaryScene"

    def test_scene_union_accepts_documentary(self) -> None:
        spec = VideoSpec.model_validate(
            {
                "width": 1080,
                "height": 1920,
                "fps": 30,
                "scenes": [documentary_vignette()],
            }
        )
        assert spec.scenes[0].type == "documentary_vignette"

    def test_scene_union_accepts_both(self) -> None:
        spec = VideoSpec.model_validate(
            {
                "width": 320,
                "height": 568,
                "fps": 30,
                "scenes": [character_scene(), environment_scene()],
            }
        )
        assert [scene.type for scene in spec.scenes] == [
            "character_scene",
            "environment_scene",
        ]
