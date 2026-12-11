"""QA upgrade tests: fail-closed scorecard, temporal frame review, contact sheets."""

from __future__ import annotations

import json
import subprocess

import pytest
from pydantic import ValidationError

from engine.qa.contact_sheet import build_contact_sheet
from engine.qa.creative import (
    CATEGORY_WEIGHTS,
    CreativeReview,
    compute_scorecard,
    run_creative_review,
)
from tests.helpers import FakeProvider, valid_plan


def review(**overrides) -> CreativeReview:
    payload = {
        "passed": True,
        "summary": "clean production",
        "categories": {
            "brand_consistency": 92,
            "composition": 90,
            "typography_readability": 88,
            "motion_quality": 87,
            "storytelling_relevance": 91,
            "scene_variety": 86,
            "character_consistency": 90,
            "environment_continuity": 88,
            "audio_delivery_integrity": 90,
            "caption_quality": 89,
            "technical_integrity": 93,
        },
        "findings": [],
        "frames_reviewed": True,
    }
    payload.update(overrides)
    return CreativeReview.model_validate(payload)


class TestScorecard:
    def test_strong_review_accepted(self):
        card = compute_scorecard(review())
        assert card.accepted
        assert card.overall >= 85
        assert card.blocking_findings == []

    def test_overall_below_threshold_rejected(self):
        weak = review(categories={name: 84 for name in review().categories})
        card = compute_scorecard(weak)
        assert not card.accepted
        assert any("below 85" in reason for reason in card.reasons)

    def test_weak_category_rejected(self):
        cats = review().categories
        cats["caption_quality"] = 60
        card = compute_scorecard(review(categories=cats))
        assert not card.accepted
        assert any("caption_quality" in reason for reason in card.reasons)

    @pytest.mark.parametrize("severity", ["critical", "hard", "major"])
    def test_blocking_severities(self, severity):
        card = compute_scorecard(
            review(
                passed=False,
                findings=[{"scene_id": "scene_001", "severity": severity, "issue": "Text clipped"}],
            )
        )
        assert not card.accepted
        assert len(card.blocking_findings) == 1
        assert severity in card.blocking_findings[0]

    @pytest.mark.parametrize("severity", ["minor", "warning", "advisory"])
    def test_non_blocking_severities(self, severity):
        card = compute_scorecard(
            review(
                findings=[{"scene_id": "scene_001", "severity": severity, "issue": "Slightly tight margin"}],
            )
        )
        assert card.accepted
        assert card.blocking_findings == []

    def test_missing_categories_fail_closed(self):
        card = compute_scorecard(review(categories={}))
        assert all(score == 0 for score in card.categories.values())
        assert card.overall == 0
        assert not card.accepted
        assert any("missing category scores" in reason for reason in card.reasons)

    def test_plan_only_review_cannot_pass_production_gate(self):
        card = compute_scorecard(review(frames_reviewed=False))
        assert not card.accepted
        assert any("vision-capable provider" in reason for reason in card.reasons)

    @pytest.mark.parametrize("score", [-1, 101, 1.5, True])
    def test_invalid_category_score_rejected(self, score):
        categories = review().categories
        categories["composition"] = score
        with pytest.raises(ValidationError):
            CreativeReview.model_validate({
                "passed": True,
                "categories": categories,
                "findings": [],
            })


class TestVisionReview:
    def test_frames_submitted_when_provider_supports_vision(self, tmp_path):
        frames = []
        for index in range(2):
            frame = tmp_path / f"scene_{index:03d}.jpg"
            frame.write_bytes(b"fake-jpeg")
            frames.append(frame)

        verdict = json.dumps({
            "passed": True,
            "summary": "frames look right",
            "categories": {},
            "findings": [],
        })

        class VisionFakeProvider(FakeProvider):
            def complete_with_images(self, system, prompt, images):
                assert len(images) == 2
                assert "REAL rendered frames" in prompt
                return self.complete(system, prompt)

        provider = VisionFakeProvider([verdict])
        review_result, _ = run_creative_review(provider, valid_plan_spec(), [], frames=frames)
        assert review_result.frames_reviewed is True

    def test_text_only_fallback_is_not_marked_as_visual_review(self, tmp_path):
        frame = tmp_path / "scene_001.jpg"
        frame.write_bytes(b"fake-jpeg")
        review_result, _ = run_creative_review(
            FakeProvider([json.dumps({"passed": True, "summary": "ok", "findings": []})]),
            valid_plan_spec(),
            [],
            frames=[frame],
        )
        assert review_result.frames_reviewed is False

    def test_no_frames_reviews_plan_only(self):
        review_result, _ = run_creative_review(
            FakeProvider([json.dumps({"passed": True, "summary": "ok", "findings": []})]),
            valid_plan_spec(),
            [],
            frames=None,
        )
        assert review_result.frames_reviewed is False


def valid_plan_spec():
    from engine.animation.scene_spec import VideoSpec

    return VideoSpec.model_validate(
        {
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {"type": "remotion_typography", "scene_id": "scene_001", "duration_seconds": 2, "title": "A"},
            ],
        }
    )


class TestContactSheet:
    @staticmethod
    def _frames(tmp_path, count):
        from static_ffmpeg import run

        ffmpeg, _ = run.get_or_fetch_platform_executables_else_raise()
        frames = []
        for index in range(count):
            frame = tmp_path / f"f{index}.jpg"
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i",
                 "color=black:s=270x480", "-frames:v", "1", str(frame)],
                check=True, capture_output=True,
            )
            frames.append(frame)
        return frames, ffmpeg

    def test_builds_tiled_sheet(self, tmp_path):
        frames, ffmpeg = self._frames(tmp_path, 6)
        sheet = build_contact_sheet(frames, tmp_path / "sheet.jpg", columns=4)
        assert sheet is not None and sheet.exists()
        probe = subprocess.run(
            [ffmpeg, "-i", str(sheet), "-f", "null", "-"], capture_output=True, text=True
        )
        assert "1080" in probe.stderr or "Video:" in probe.stderr

    def test_pads_partial_grid(self, tmp_path):
        frames, _ = self._frames(tmp_path, 5)
        sheet = build_contact_sheet(frames, tmp_path / "sheet5.jpg", columns=4)
        assert sheet is not None and sheet.exists()

    def test_empty_frames_return_none(self, tmp_path):
        assert build_contact_sheet([], tmp_path / "none.jpg") is None

    def test_no_filler_left_behind(self, tmp_path):
        frames, _ = self._frames(tmp_path, 3)
        build_contact_sheet(frames, tmp_path / "sheet3.jpg", columns=4)
        assert not (tmp_path / "_filler.jpg").exists()


class TestContinuityCategories:
    def test_weights_include_continuity_categories(self):
        assert "character_consistency" in CATEGORY_WEIGHTS
        assert "environment_continuity" in CATEGORY_WEIGHTS
        assert abs(sum(CATEGORY_WEIGHTS.values()) - 1.0) < 1e-9

    def test_missing_continuity_categories_fail_closed(self):
        payload = json.loads(review().model_dump_json())
        del payload["categories"]["character_consistency"]
        del payload["categories"]["environment_continuity"]
        card = compute_scorecard(CreativeReview.model_validate(payload))
        assert not card.accepted
        assert any("character_consistency" in reason for reason in card.reasons)
        assert any("environment_continuity" in reason for reason in card.reasons)

    def test_weak_character_consistency_blocks(self):
        cats = review().categories
        cats["character_consistency"] = 55
        card = compute_scorecard(review(categories=cats))
        assert not card.accepted
        assert any("character_consistency" in reason for reason in card.reasons)

    def test_scenes_payload_carries_visual_context(self):
        from engine.animation.scene_spec import VideoSpec

        spec = VideoSpec.model_validate(
            {
                "title": "t",
                "width": 320,
                "height": 568,
                "fps": 30,
                "scenes": [
                    {
                        "type": "character_scene",
                        "scene_id": "scene_001",
                        "duration_seconds": 2.0,
                        "label": "You keep replaying it",
                        "character": {
                            "archetype": "figure",
                            "pose": "standing",
                            "action": "hesitating",
                            "accent_role": "accent_primary",
                        },
                        "environment": {"kind": "room", "motion": "static", "intensity": 0.5},
                        "shot": {
                            "shot_type": "medium",
                            "camera_movement": "push_in",
                            "intent": "Hesitation in a dark room",
                        },
                    },
                    {
                        "type": "character_scene",
                        "scene_id": "scene_002",
                        "duration_seconds": 2.0,
                        "character": {
                            "archetype": "shadow",
                            "pose": "hunched",
                            "action": "walking",
                            "accent_role": "semantic_tension",
                        },
                    },
                ],
            }
        )
        provider = FakeProvider(
            [json.dumps({"passed": True, "summary": "ok", "findings": []})]
        )
        run_creative_review(provider, spec, [])
        prompt = provider.calls[0][1]
        assert '"character_archetype": "figure"' in prompt
        assert '"character_archetype": "shadow"' in prompt
        assert '"environment_kind": "room"' in prompt
        assert '"camera_movement": "push_in"' in prompt
        assert '"shot_intent": "Hesitation in a dark room"' in prompt

    def test_prompt_explains_continuity_expectations(self):
        provider = FakeProvider(
            [json.dumps({"passed": True, "summary": "ok", "findings": []})]
        )
        run_creative_review(provider, valid_plan_spec(), [])
        prompt = provider.calls[0][1]
        assert "character_consistency" in prompt
        assert "environment_continuity" in prompt
        assert "archetype must read as the same person" in prompt
        assert "do not penalize their absence" in prompt
