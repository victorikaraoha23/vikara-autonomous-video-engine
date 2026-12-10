"""QA upgrade tests: scorecard policy, contact sheet, vision frame review."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.qa.contact_sheet import build_contact_sheet
from engine.qa.creative import (
    CreativeFinding,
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
            "audio_quality": 90,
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

    def test_missing_categories_default_to_threshold(self):
        card = compute_scorecard(review(categories={}))
        assert all(score == 80 for score in card.categories.values())
        assert card.overall == 80
        assert not card.accepted
        assert any("below 85" in reason for reason in card.reasons)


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

    def test_text_only_fallback_for_non_vision_provider(self, tmp_path):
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
    def test_builds_tiled_sheet(self, tmp_path):
        from static_ffmpeg import run

        ffmpeg, _ = run.get_or_fetch_platform_executables_else_raise()
        import subprocess

        frames = []
        for index in range(6):
            frame = tmp_path / f"f{index}.jpg"
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i",
                 f"color=black:s=270x480", "-frames:v", "1", str(frame)],
                check=True, capture_output=True,
            )
            frames.append(frame)
        sheet = build_contact_sheet(frames, tmp_path / "sheet.jpg", columns=4)
        assert sheet is not None and sheet.exists()
        probe = subprocess.run(
            [ffmpeg, "-i", str(sheet), "-f", "null", "-"], capture_output=True, text=True
        )
        assert "1080" in probe.stderr or "Video:" in probe.stderr

    def test_pads_partial_grid(self, tmp_path):
        from static_ffmpeg import run

        ffmpeg, _ = run.get_or_fetch_platform_executables_else_raise()
        import subprocess

        frames = []
        for index in range(5):
            frame = tmp_path / f"f{index}.jpg"
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=270x480",
                 "-frames:v", "1", str(frame)],
                check=True, capture_output=True,
            )
            frames.append(frame)
        sheet = build_contact_sheet(frames, tmp_path / "sheet5.jpg", columns=4)
        assert sheet is not None and sheet.exists()

    def test_empty_frames_return_none(self, tmp_path):
        assert build_contact_sheet([], tmp_path / "none.jpg") is None

    def test_no_filler_left_behind(self, tmp_path):
        from static_ffmpeg import run

        ffmpeg, _ = run.get_or_fetch_platform_executables_else_raise()
        import subprocess

        frames = []
        for index in range(3):
            frame = tmp_path / f"f{index}.jpg"
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=270x480",
                 "-frames:v", "1", str(frame)],
                check=True, capture_output=True,
            )
            frames.append(frame)
        build_contact_sheet(frames, tmp_path / "sheet3.jpg", columns=4)
        assert not (tmp_path / "_filler.jpg").exists()
