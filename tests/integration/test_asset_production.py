from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import reset_database

from engine.animation.scene_spec import VideoSpec
from engine.assets.planner import collect_requests, plan_job_assets
from engine.assets.procedural import build_gradient_background
from engine.assets.validation import validate_asset_file
from engine.database.session import create_all, get_engine
from engine.rendering.blender_renderer import blender_available
from engine.rendering.ffmpeg import _tool_paths
from engine.rendering.remotion_renderer import remotion_project_dir


def _ffmpeg_ready() -> bool:
    try:
        _tool_paths()
        return True
    except Exception:
        return False


needs_ffmpeg = pytest.mark.skipif(not _ffmpeg_ready(), reason="ffmpeg not available")
needs_blender = pytest.mark.skipif(not blender_available(), reason="Blender binary not available")
needs_renderers = pytest.mark.skipif(
    not (_ffmpeg_ready() and blender_available() and (remotion_project_dir() / "node_modules" / ".bin" / "remotion").exists()),
    reason="ffmpeg, Blender, and Remotion required",
)


@pytest.fixture(autouse=True)
def _db():
    reset_database()
    create_all(get_engine())


def _spec() -> VideoSpec:
    return VideoSpec.model_validate(
        {
            "title": "Asset production",
            "width": 320,
            "height": 568,
            "fps": 30,
            "scenes": [
                {
                    "type": "remotion_typography",
                    "scene_id": "scene_001",
                    "duration_seconds": 1.0,
                    "title": "Assets first.",
                    "background": "gradient",
                },
                {
                    "type": "blender_3d",
                    "scene_id": "scene_002",
                    "duration_seconds": 1.0,
                    "visual_goal": "A spinning shape.",
                    "objects": [
                        {"asset_id": "obj1", "geometry": "icosphere", "color": "#df1377", "scale": 1.0}
                    ],
                    "render": {"engine": "BLENDER_WORKBENCH", "samples": 1},
                },
            ],
        }
    )


@needs_ffmpeg
def test_gradient_background_is_valid_png(tmp_path: Path):
    output = tmp_path / "bg.png"
    build_gradient_background({"style": "gradient", "width": 320, "height": 568}, output)
    info = validate_asset_file(output, "background")
    assert (info["width"], info["height"]) == (320, 568)


@needs_blender
def test_procedural_geometry_asset_is_valid_blend(tmp_path: Path):
    from engine.assets.procedural import build_blender_geometry

    output = tmp_path / "obj.blend"
    build_blender_geometry(
        {"asset_id": "test_obj", "geometry": "icosphere", "color": "#df1377", "scale": 1.0},
        output,
    )
    assert validate_asset_file(output, "geometry") == {}


@needs_renderers
def test_worker_spec_job_produces_asset_manifest(tmp_path: Path, monkeypatch):
    from engine.database.repositories import JobRepository, Job
    from engine.orchestration.worker import Worker
    from engine.rendering.remotion_renderer import job_dir

    repo = JobRepository()
    repo.create(
        Job(
            id="job_assets",
            status="queued",
            stage="validate",
            title="assets",
            request={"spec": True},
            scenes=[],
            spec=_spec().model_dump(),
        )
    )
    worker = Worker(worker_id="asset-worker")
    claimed = repo.claim_next_queued(worker.worker_id)
    worker.process_job(claimed.id)
    finished = repo.get("job_assets")
    assert finished.status == "completed"

    stages = {s.stage: s.status for s in worker.stages.get_stages("job_assets")}
    assert stages == {
        "validate": "completed",
        "assets": "completed",
        "audio": "completed",
        "qa": "completed",
        "render": "completed",
    }
    manifest_path = Path(job_dir("job_assets")) / "assets" / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert {a["type"] for a in manifest["assets"]} == {"background", "geometry"}
    for entry in manifest["assets"]:
        assert entry["status"] == "validated"
        assert Path(entry["file"]).exists()

    events = [e.event for e in repo.get_events("job_assets")]
    assert "assets_ready" in events


