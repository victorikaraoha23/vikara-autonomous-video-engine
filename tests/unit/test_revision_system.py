"""Revision system tests: finding triage, targeted scene repair, audit log."""

from __future__ import annotations

import json

import pytest

from engine.animation.scene_spec import VideoSpec
from engine.director.director import Director
from engine.director.revision import (
    MAX_SCENE_REPAIRS_PER_ATTEMPT,
    RepairAction,
    RevisionAttempt,
    classify_findings,
    load_revision_log,
    next_revision_action,
    write_revision_log,
)
from engine.qa.creative import CreativeFinding
from tests.helpers import FakeProvider


def spec() -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "Overthink",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "kinetic_type",
                    "scene_id": "scene_001",
                    "duration_seconds": 3.0,
                    "phrase": "Your brain loops the same thought",
                    "emphasis": ["loops"],
                    "motif": "gradient",
                },
                {
                    "type": "quote_insight",
                    "scene_id": "scene_002",
                    "duration_seconds": 2.5,
                    "quote": "Thoughts are not facts.",
                    "kind": "insight",
                },
            ],
        }
    )


def finding(
    severity: str = "major",
    scene_id: str | None = "scene_001",
    issue: str = "Headline is clipped at the safe area.",
) -> CreativeFinding:
    return CreativeFinding(severity=severity, scene_id=scene_id, issue=issue)


def repaired_scene_text(**overrides) -> str:
    payload = {
        "type": "kinetic_type",
        "scene_id": "scene_001",
        "duration_seconds": 3.0,
        "phrase": "Your brain loops one thought too many",
        "emphasis": ["loops"],
        "motif": "waves",
    }
    payload.update(overrides)
    return json.dumps(payload)


class TestTriage:
    def test_scene_finding_targets_scene_repair(self):
        triage = classify_findings([finding()], spec())
        assert triage.scene_targets == {
            "scene_001": ["Headline is clipped at the safe area."]
        }
        assert triage.replan_findings == []
        assert next_revision_action(triage) is RepairAction.SCENE_REPAIR

    def test_scene_id_in_issue_text_is_resolved(self):
        triage = classify_findings(
            [finding(scene_id=None, issue="scene_002 quote panel is unreadable")],
            spec(),
        )
        assert "scene_002" in triage.scene_targets
        assert triage.replan_findings == []

    def test_unknown_scene_id_falls_back_to_replan(self):
        triage = classify_findings(
            [finding(scene_id="scene_009", issue="Pacing drags in the middle")],
            spec(),
        )
        assert triage.scene_targets == {}
        assert len(triage.replan_findings) == 1
        assert next_revision_action(triage) is RepairAction.FULL_REPLAN

    def test_ambiguous_issue_mentions_two_scenes(self):
        triage = classify_findings(
            [
                finding(
                    scene_id=None,
                    issue="Both scene_001 and scene_002 feel off-balance",
                )
            ],
            spec(),
        )
        assert triage.scene_targets == {}
        assert len(triage.replan_findings) == 1

    def test_nonblocking_findings_are_logged_only(self):
        triage = classify_findings(
            [finding(severity="minor"), finding(severity="advisory")],
            spec(),
        )
        assert triage.scene_targets == {}
        assert triage.replan_findings == []
        assert len(triage.logged) == 2
        assert next_revision_action(triage) is RepairAction.HUMAN_REVIEW

    def test_ladder_prefers_scene_repair_over_replan(self):
        triage = classify_findings(
            [finding(), finding(scene_id=None, issue="Pacing drags")],
            spec(),
        )
        assert next_revision_action(triage) is RepairAction.SCENE_REPAIR

    def test_empty_triage_has_no_auto_action(self):
        triage = classify_findings([], spec())
        assert triage.has_auto_action is False


class TestSceneRepair:
    def test_repair_swaps_only_target_scene(self):
        before = [scene.model_dump() for scene in spec().scenes]
        provider = FakeProvider([repaired_scene_text()])
        director = Director(provider, repair_attempts=0)
        new_spec, changed, failures, _ = director.repair_scenes(
            spec(), {"scene_001": ["Headline is clipped"]}
        )
        assert changed == ["scene_001"]
        assert failures == []
        after = [scene.model_dump() for scene in new_spec.scenes]
        assert after[1] == before[1]
        assert after[0]["motif"] == "waves"
        assert after[0]["scene_id"] == "scene_001"

    def test_repair_forces_original_scene_id(self):
        provider = FakeProvider([repaired_scene_text(scene_id="scene_042")])
        director = Director(provider, repair_attempts=0)
        new_spec, changed, failures, _ = director.repair_scenes(
            spec(), {"scene_001": ["fix"]}
        )
        assert changed == ["scene_001"]
        assert failures == []
        assert new_spec.scenes[0].scene_id == "scene_001"

    def test_repair_keeps_original_on_invalid_payload(self):
        provider = FakeProvider([json.dumps({"type": "process_flow"})])
        director = Director(provider, repair_attempts=0)
        original = spec()
        new_spec, changed, failures, _ = director.repair_scenes(
            original, {"scene_001": ["fix"]}
        )
        assert changed == []
        assert len(failures) == 1
        assert failures[0].startswith("scene_001:")
        assert new_spec == original

    def test_repair_reprompts_then_succeeds(self):
        provider = FakeProvider(
            [json.dumps({"type": "process_flow"}), repaired_scene_text()]
        )
        director = Director(provider, repair_attempts=1)
        _, changed, failures, _ = director.repair_scenes(
            spec(), {"scene_001": ["fix"]}
        )
        assert changed == ["scene_001"]
        assert failures == []
        assert len(provider.calls) == 2
        assert "previous response was invalid" in provider.calls[1][1]

    def test_repair_prompt_carries_findings_and_contract(self):
        provider = FakeProvider([repaired_scene_text()])
        director = Director(provider, repair_attempts=0)
        director.repair_scenes(spec(), {"scene_001": ["Headline clipped"]})
        system, prompt = provider.calls[0]
        assert "Headline clipped" in prompt
        assert '"scene_id" exactly "scene_001"' in prompt
        assert "kinetic_type" in prompt
        assert system

    def test_repair_caps_scenes_per_attempt(self):
        scenes = []
        for index in range(1, 7):
            if index % 2:
                scenes.append(
                    {
                        "type": "kinetic_type",
                        "scene_id": f"scene_{index:03d}",
                        "duration_seconds": 1.5,
                        "phrase": f"Loop number {index}",
                    }
                )
            else:
                scenes.append(
                    {
                        "type": "quote_insight",
                        "scene_id": f"scene_{index:03d}",
                        "duration_seconds": 1.5,
                        "quote": f"Insight {index}",
                    }
                )
        wide = VideoSpec.model_validate(
            {"title": "Wide", "width": 320, "height": 568, "fps": 30, "scenes": scenes}
        )
        provider = FakeProvider([repaired_scene_text()] * MAX_SCENE_REPAIRS_PER_ATTEMPT)
        director = Director(provider, repair_attempts=0)
        targets = {f"scene_{index:03d}": ["fix"] for index in range(1, 7)}
        _, changed, failures, _ = director.repair_scenes(wide, targets)
        assert len(provider.calls) == MAX_SCENE_REPAIRS_PER_ATTEMPT
        assert len(changed) == MAX_SCENE_REPAIRS_PER_ATTEMPT
        assert failures == []

    def test_repair_with_no_resolvable_targets_raises(self):
        director = Director(FakeProvider([]), repair_attempts=0)
        with pytest.raises(ValueError):
            director.repair_scenes(spec(), {"scene_009": ["fix"]})

    def test_repaired_scene_missing_required_field_fails_validation(self):
        provider = FakeProvider(
            [json.dumps({"type": "kinetic_type", "scene_id": "scene_001"})]
        )
        director = Director(provider, repair_attempts=0)
        _, changed, failures, _ = director.repair_scenes(
            spec(), {"scene_001": ["fix"]}
        )
        assert changed == []
        assert failures and "scene_001" in failures[0]


class TestRevisionLog:
    def test_roundtrip(self, tmp_path):
        attempt = RevisionAttempt(
            attempt=1,
            action=RepairAction.SCENE_REPAIR,
            findings_considered=2,
            issues=["a", "b"],
            scene_ids=["scene_001"],
            scenes_changed=["scene_001"],
            repair_failures=[],
            outcome="revised",
            usage={"total_tokens": 42},
        )
        path = write_revision_log(tmp_path, [attempt])
        loaded = load_revision_log(tmp_path)
        assert path.name == "revisions.json"
        assert loaded == [attempt]
        record = json.loads(path.read_text())[0]
        assert record["action"] == "scene_repair"

    def test_missing_log_is_empty(self, tmp_path):
        assert load_revision_log(tmp_path) == []

    def test_corrupt_log_is_empty(self, tmp_path):
        (tmp_path / "revisions.json").write_text("{not json", encoding="utf-8")
        assert load_revision_log(tmp_path) == []
