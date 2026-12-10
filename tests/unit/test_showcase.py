"""Showcase spec tests: the reference specs must pass every strict contract."""

from __future__ import annotations

import pytest

from engine.animation.scene_spec import MAX_SCENE_DURATION_SECONDS, VideoSpec
from engine.animation.families import REMOTION_FAMILY_TYPES
from engine.showcase.loop_lore import (
    PRIMARY_TOPIC,
    SHOWCASE_NARRATION,
    SHOWCASE_SPECS,
    VARIANT_TOPIC,
    name_forgetting_spec,
    overthink_spec,
)


@pytest.mark.parametrize("builder", [overthink_spec, name_forgetting_spec])
class TestShowcaseSpecs:
    def test_validates_against_video_spec(self, builder):
        spec = builder()
        assert isinstance(spec, VideoSpec)
        assert spec.spec_version == "1"
        assert spec.width == 1080 and spec.height == 1920
        assert spec.fps == 30

    def test_duration_within_showcase_band(self, builder):
        spec = builder()
        total = sum(scene.duration_seconds for scene in spec.scenes)
        assert 20.0 <= total <= 30.0
        assert all(scene.duration_seconds <= MAX_SCENE_DURATION_SECONDS for scene in spec.scenes)

    def test_scene_ids_sequential(self, builder):
        spec = builder()
        ids = [scene.scene_id for scene in spec.scenes]
        assert ids == [f"scene_{index:03d}" for index in range(1, len(ids) + 1)]

    def test_uses_only_remotion_families(self, builder):
        spec = builder()
        for scene in spec.scenes:
            assert scene.type in REMOTION_FAMILY_TYPES

    def test_topics_are_loop_lore(self, builder):
        spec = builder()
        assert spec.title in {PRIMARY_TOPIC, VARIANT_TOPIC}


class TestPrimaryShowcase:
    def test_six_or_more_distinct_families(self):
        spec = overthink_spec()
        families = {scene.type for scene in spec.scenes}
        assert len(families) >= 6
        assert len(families) == len(spec.scenes)

    def test_feedback_loop_is_present(self):
        spec = overthink_spec()
        flows = [scene for scene in spec.scenes if scene.type == "process_flow"]
        assert flows and flows[0].loop is True


class TestVariantShowcase:
    def test_brand_consistency_with_primary(self):
        primary = overthink_spec()
        variant = name_forgetting_spec()
        assert primary.spec_version == variant.spec_version
        assert (primary.width, primary.height, primary.fps) == (
            variant.width, variant.height, variant.fps
        )
        from engine.creative.brand import brand_tokens_json, load_brand

        tokens = load_brand("loop_lore", "1")
        assert brand_tokens_json(tokens)
        primary_transitions = {
            scene.transition_in for scene in primary.scenes
        } | {scene.transition_out for scene in primary.scenes}
        variant_transitions = {
            scene.transition_in for scene in variant.scenes
        } | {scene.transition_out for scene in variant.scenes}
        assert variant_transitions <= primary_transitions

    def test_distinct_families(self):
        spec = name_forgetting_spec()
        families = {scene.type for scene in spec.scenes}
        assert len(families) >= 5


class TestNarrationScripts:
    def test_every_topic_has_a_script(self):
        assert set(SHOWCASE_NARRATION) == set(SHOWCASE_SPECS)

    @pytest.mark.parametrize("builder", [overthink_spec, name_forgetting_spec])
    def test_sentence_count_matches_scene_count(self, builder):
        from engine.audio.segments import split_sentences

        spec = builder()
        script = SHOWCASE_NARRATION[
            "overthinking" if builder is overthink_spec else "name_forgetting"
        ]
        assert len(split_sentences(script)) == len(spec.scenes)

    def test_sentences_are_speakable_length(self):
        for script in SHOWCASE_NARRATION.values():
            for sentence in script.split("."):
                if sentence.strip():
                    assert len(sentence.split()) <= 16


class TestRegistry:
    def test_all_specs_build(self):
        for name, builder in SHOWCASE_SPECS.items():
            assert builder().title
