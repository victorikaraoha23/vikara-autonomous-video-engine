from __future__ import annotations

import json
from pathlib import Path

import pytest

import engine.orchestration.worker as worker_module
from engine.database.repositories import JobRepository
from engine.database.session import create_all, get_engine
from engine.director.providers import ProviderError
from engine.orchestration.worker import Worker
from engine.rendering.blender_renderer import blender_available
from engine.rendering.remotion_renderer import job_dir, remotion_project_dir
from tests.conftest import reset_database
from tests.helpers import FakeProvider, plan_text, valid_plan

REMOTION_INSTALLED = (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()
BLENDER_READY = blender_available()
needs_renderers = pytest.mark.skipif(
    not (REMOTION_INSTALLED and BLENDER_READY),
    reason="Remotion node_modules or Blender binary not available",
)


def _brief_job(job_id: str = "job_directed", **overrides) -> dict:
    data = dict(
        id=job_id,
        status="queued",
        stage="direct",
        title="directed test",
        request={"brief": "A ten-second explainer about time dilation.", "width": 320, "height": 568, "fps": 30},
        scenes=[],
        spec=None,
    )
    data.update(overrides)
    return data


@pytest.fixture()
def worker() -> Worker:
    reset_database()
    create_all(get_engine())
    return Worker(worker_id="director-test-worker")


def test_brief_job_without_provider_fails_permanently(worker: Worker):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_noprovider")))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "failed"
    assert finished.attempts == 1
    assert "No AI provider configured" in finished.error


def test_provider_outage_is_retryable(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_outage", max_attempts=2)))
    monkeypatch.setattr(
        worker_module, "build_provider",
        lambda settings: FakeProvider([ProviderError("provider down")]),
    )
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "queued"
    assert finished.next_attempt_at is not None
    stages = {s.stage: s.status for s in worker.stages.get_stages(claimed.id)}
    assert stages.get("direct") == "retrying"


def test_invalid_storyboard_fails_without_provider_recall(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_badspec")))
    provider = FakeProvider(["garbage output", "still garbage"])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "failed"
    assert finished.attempts == 1
    assert "invalid storyboard" in finished.error
    assert len(provider.calls) == 2


def test_structural_storyboard_violation_fails_before_assets(worker, monkeypatch):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_badbeats")))
    plan = valid_plan()
    plan["beats"] = [
        {"role": "hook", "scene_ids": ["scene_001"], "purpose": "Grab attention fast."}
    ]
    provider = FakeProvider([json.dumps(plan), json.dumps(plan)])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "failed"
    assert finished.attempts == 1
    assert "scene_002" in finished.error
    assert not (Path(job_dir("job_badbeats")) / "assets").exists()
    assert not (Path(job_dir("job_badbeats")) / "storyboard.json").exists()
    assert len(provider.calls) == 2


@needs_renderers
def test_directed_brief_job_renders(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_render_directed")))
    provider = FakeProvider([plan_text()])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    assert finished.spec is not None
    assert finished.scenes == ["scene_001", "scene_002"]
    stages = {s.stage: s.status for s in worker.stages.get_stages(claimed.id)}
    assert stages == {
        "direct": "completed",
        "assets": "completed",
        "audio": "completed",
        "qa": "completed",
        "render": "completed",
    }
    events = [event.event for event in repo.get_events(claimed.id)]
    assert "storyboard_validated" in events
    storyboard_path = Path(job_dir("job_render_directed")) / "storyboard.json"
    assert storyboard_path.exists()
    document = json.loads(storyboard_path.read_text(encoding="utf-8"))
    assert document["valid"] is True
    assert document["scene_count"] == 2
    assert document["scenes"][1]["rendering_backend"] == "blender"


@needs_renderers
def test_directed_retry_reuses_validated_spec_without_provider_call(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_spec_reuse")))
    provider = FakeProvider([plan_text()])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    assert repo.get(claimed.id).status == "completed"
    assert len(provider.calls) == 1

    repo.update(claimed.id, status="failed", claimed_by=None, heartbeat_at=None)
    repo.transition(claimed.id, "queued", stage="direct", error=None, attempts=0)
    claimed_again = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed_again.id)
    finished = repo.get(claimed.id)
    assert finished.status == "completed"
    assert len(provider.calls) == 1


def test_script_input_always_uses_director(worker: Worker, monkeypatch):
    repo = JobRepository()
    script = "The clock ticks once. Then it ticks again, slower."
    repo.create(
        worker_module.Job(
            **_brief_job(
                "job_script_directed",
                request={"script": script, "width": 320, "height": 568, "fps": 30},
            )
        )
    )
    provider = FakeProvider(["no valid json here", "still no json"])
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    _system, prompt = provider.calls[0]
    assert script in prompt
    assert "VERBATIM" in prompt
    finished = repo.get(claimed.id)
    assert finished.status == "failed"
    assert "invalid storyboard" in finished.error

 
def test_director_metadata_is_passed_into_render_pipeline(worker: Worker, monkeypatch):
    repo = JobRepository()
    repo.create(worker_module.Job(**_brief_job("job_director_metadata")))
    provider = FakeProvider(
        [
            plan_text(
                beats=[
                    {
                        "role": "hook",
                        "scene_ids": ["scene_001"],
                        "purpose": "Grab attention fast.",
                    },
                    {
                        "role": "explanation",
                        "scene_ids": ["scene_002"],
                        "purpose": "Show how time dilates.",
                    },
                ]
            )
        ]
    )
    monkeypatch.setattr(worker_module, "build_provider", lambda settings: provider)
    captured = {}
    monkeypatch.setattr(
        worker,
        "_render_and_complete",
        lambda job, spec, beat_roles=None: captured.update(
            job=job, spec=spec, beat_roles=beat_roles
        ),
    )
    claimed = repo.claim_next_queued(worker.worker_id)
    worker._execute_directed_job(claimed)
    assert captured["job"].narration_script == "Time behaves differently near a black hole."
    assert captured["job"].title == "The Clock and the Black Hole"
    assert len(captured["spec"].scenes) == 2
    assert captured["beat_roles"] == {"scene_001": "hook", "scene_002": "explanation"}
