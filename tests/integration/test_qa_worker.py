from __future__ import annotations

import json
from pathlib import Path

import pytest

import engine.orchestration.worker as worker_module
from engine.database.models import Job
from engine.database.repositories import JobRepository
from engine.database.session import create_all, get_engine
from engine.orchestration.worker import Worker
from engine.rendering.remotion_renderer import job_dir, remotion_project_dir
from tests.conftest import reset_database
from tests.helpers import FakeProvider, valid_plan

REMOTION_INSTALLED = (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()
needs_remotion = pytest.mark.skipif(
    not REMOTION_INSTALLED, reason="Remotion node_modules not available"
)


def _spec_job(job_id: str) -> Job:
    return Job(
        id=job_id,
        status="queued",
        stage="render",
        title="qa test",
        request={"spec": True},
        scenes=[],
        spec={
            "title": "QA test",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Quality matters.",
                    "background": "gradient",
                }
            ],
        },
    )


def _revised_plan_text() -> str:
    plan = valid_plan()
    plan["spec"]["scenes"] = [
        {
            "type": "remotion_typography",
            "scene_id": "scene_001",
            "duration_seconds": 1.0,
            "title": "Time bends.",
            "background": "gradient",
        },
        {
            "type": "remotion_typography",
            "scene_id": "scene_002",
            "duration_seconds": 1.0,
            "title": "And light escapes.",
            "background": "light",
        },
    ]
    plan["spec"]["title"] = "Revised"
    return json.dumps(plan)


def _verdict(passed: bool, scene_id: str | None = "scene_001") -> str:
    return json.dumps(
        {
            "passed": passed,
            "summary": "fine" if passed else "weak opening",
            "findings": [] if passed else [
                {"scene_id": scene_id, "severity": "major", "issue": "Opening lacks contrast"}
            ],
        }
    )


def _repaired_scene_text() -> str:
    return json.dumps(
        {
            "type": "remotion_typography",
            "scene_id": "scene_001",
            "duration_seconds": 1.0,
            "title": "Repaired opening.",
            "background": "light",
        }
    )


@pytest.fixture()
def worker() -> Worker:
    reset_database()
    create_all(get_engine())
    return Worker(worker_id="qa-worker")


@needs_remotion
def test_worker_runs_technical_qa_and_completes(worker: Worker):
    repo = JobRepository()
    repo.create(_spec_job("job_qa1"))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)

    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    stages = {s.stage: s.status for s in worker.stages.get_stages(claimed.id)}
    assert stages == {
        "validate": "completed",
        "assets": "completed",
        "audio": "completed",
        "qa": "completed",
        "render": "completed",
    }
    output_dir = Path(job_dir(claimed.id))
    technical = json.loads((output_dir / "qa" / "technical_report.json").read_text())
    assert technical["passed"] is True
    assert (output_dir / "qa" / "sampled_frames" / "scene_001.jpg").exists()
    events = [event.event for event in repo.get_events(claimed.id)]
    assert "qa_completed" in events
    assert "qa_failed" not in events


@needs_remotion
def test_scene_finding_triggers_targeted_scene_repair(worker: Worker, monkeypatch):
    provider = FakeProvider([
        _verdict(False, "scene_001"),
        _repaired_scene_text(),
        _verdict(True),
    ])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    monkeypatch.setattr(worker.settings, "qa_creative_review", True)

    repo = JobRepository()
    repo.create(_spec_job("job_qa2"))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)

    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    assert len(finished.spec["scenes"]) == 1
    assert finished.spec["scenes"][0]["title"] == "Repaired opening."
    events = [event.event for event in repo.get_events(claimed.id)]
    assert "qa_revision_attempt" in events
    assert "qa_completed" in events

    output_dir = Path(job_dir(claimed.id))
    log = json.loads((output_dir / "qa" / "revisions.json").read_text())
    assert log[0]["action"] == "scene_repair"
    assert log[0]["scenes_changed"] == ["scene_001"]
    creative = json.loads((output_dir / "qa" / "creative_report.json").read_text())
    assert creative["passed"] is True

    rendered_ids = [
        s["scene_id"]
        for s in json.loads((output_dir / "manifest.json").read_text())["timeline"]["scenes"]
    ]
    assert rendered_ids == ["scene_001"]


@needs_remotion
def test_global_finding_triggers_full_replan(worker: Worker, monkeypatch):
    provider = FakeProvider([
        _verdict(False, None),
        _revised_plan_text(),
        _verdict(True, None),
    ])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    monkeypatch.setattr(worker.settings, "qa_creative_review", True)

    repo = JobRepository()
    repo.create(_spec_job("job_qa2b"))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)

    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    assert finished.spec["title"] == "Revised"
    assert len(finished.spec["scenes"]) == 2
    events = [event.event for event in repo.get_events(claimed.id)]
    assert "qa_revision_attempt" in events
    assert "qa_completed" in events

    output_dir = Path(job_dir(claimed.id))
    log = json.loads((output_dir / "qa" / "revisions.json").read_text())
    assert log[0]["action"] == "full_replan"


@needs_remotion
def test_revision_budget_exhausted_completes_with_review_flag(worker: Worker, monkeypatch):
    provider = FakeProvider([_verdict(False), _verdict(False)])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    monkeypatch.setattr(worker.settings, "qa_creative_review", True)
    monkeypatch.setattr(worker.settings, "qa_max_creative_revisions", 0)

    repo = JobRepository()
    repo.create(_spec_job("job_qa3"))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)

    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    events = [
        (event.event, event.detail) for event in repo.get_events(claimed.id)
    ]
    qa_events = [detail for name, detail in events if name == "qa_completed"]
    assert qa_events and qa_events[-1]["needs_human_review"] is True
    assert "qa_human_review_required" in [name for name, _ in events]
    output_dir = Path(job_dir(claimed.id))
    log = json.loads((output_dir / "qa" / "revisions.json").read_text())
    assert log[0]["action"] == "human_review"
    assert log[0]["outcome"] == "human_review"
