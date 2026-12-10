from __future__ import annotations

import json
from pathlib import Path

import pytest

import engine.audio.production as production_module
from engine.database.models import Job
from engine.database.repositories import JobRepository
from engine.database.session import create_all, get_engine
from engine.orchestration.worker import Worker
from engine.rendering.remotion_renderer import job_dir, remotion_project_dir
from tests.conftest import reset_database
from tests.unit.test_audio_production import FakeTTS

REMOTION_INSTALLED = (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()
needs_remotion = pytest.mark.skipif(
    not REMOTION_INSTALLED, reason="Remotion node_modules not available"
)


def _spec_job(job_id: str, narration: str | None = None, **request_extra) -> Job:
    request: dict = {"spec": True}
    if narration is not None:
        request["narration_script"] = narration
    request.update(request_extra)
    return Job(
        id=job_id,
        status="queued",
        stage="render",
        title="audio test",
        request=request,
        scenes=[],
        spec={
            "title": "Audio test",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Listen to this.",
                },
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_002",
                    "duration_seconds": 1.0,
                    "title": "And this.",
                },
            ],
        },
    )


@pytest.fixture()
def worker() -> Worker:
    reset_database()
    create_all(get_engine())
    return Worker(worker_id="audio-worker")


@pytest.fixture()
def fake_tts(monkeypatch):
    provider = FakeTTS()
    monkeypatch.setattr(production_module, "build_narration_provider", lambda settings: provider)
    return provider


@needs_remotion
def test_worker_produces_narration_music_captions_and_muxes(worker: Worker, fake_tts):
    repo = JobRepository()
    narration = "First sentence goes here. Second sentence follows now."
    repo.create(_spec_job("job_audio1", narration=narration))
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
    manifest = json.loads((output_dir / "audio" / "manifest.json").read_text())
    assert manifest["audio_present"] is True
    assert manifest["narration_provider"] == "fake_tts"
    assert all(s["status"] == "validated" for s in manifest["segments"])
    assert manifest["captions"]["events"] > 0
    assert (output_dir / "captions.srt").exists()
    assert (output_dir / "captions.vtt").exists()
    assert fake_tts.calls  # narration was spoken through the provider

    assert manifest["mix"]["duration_seconds"] == pytest.approx(2.0, abs=0.3)
    assert finished.output_file and Path(finished.output_file).exists()
    video_manifest = json.loads((output_dir / "manifest.json").read_text())
    assert video_manifest["audio_muxed"] is True
    assert video_manifest["probed"]["has_audio"] is True

    events = [event.event for event in repo.get_events(claimed.id)]
    assert "audio_ready" in events


@needs_remotion
def test_worker_music_only_without_narration(worker: Worker):
    repo = JobRepository()
    repo.create(_spec_job("job_audio2"))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)

    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    output_dir = Path(job_dir(claimed.id))
    manifest = json.loads((output_dir / "audio" / "manifest.json").read_text())
    assert manifest["audio_present"] is True
    assert manifest["segments"] == []
    assert manifest["music"] is not None
    video_manifest = json.loads((output_dir / "manifest.json").read_text())
    assert video_manifest["probed"]["has_audio"] is True


@needs_remotion
def test_worker_without_music_has_no_audio_track(worker: Worker):
    repo = JobRepository()
    repo.create(_spec_job("job_audio3", include_music=False))
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)

    finished = repo.get(claimed.id)
    assert finished.status == "completed", finished.error
    output_dir = Path(job_dir(claimed.id))
    manifest = json.loads((output_dir / "audio" / "manifest.json").read_text())
    assert manifest["audio_present"] is False
    video_manifest = json.loads((output_dir / "manifest.json").read_text())
    assert video_manifest["audio_muxed"] is False
    assert video_manifest["probed"]["has_audio"] is False
