from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import reset_database

from engine.animation.scene_spec import VideoSpec
from engine.assets.library import AssetCapabilityError, AssetError, AssetLibrary
from engine.assets.planner import collect_requests, plan_job_assets
from engine.assets.registry import AssetRequest
from engine.database.session import create_all, get_engine


@pytest.fixture(autouse=True)
def _db():
    reset_database()
    create_all(get_engine())


def _spec(scenes: list[dict]) -> VideoSpec:
    return VideoSpec.model_validate(
        {"title": "t", "width": 320, "height": 568, "fps": 30, "scenes": scenes}
    )


TYPO = {
    "type": "remotion_typography",
    "scene_id": "scene_001",
    "duration_seconds": 1.0,
    "title": "Hello.",
    "background": "gradient",
}
BLENDER = {
    "type": "blender_3d",
    "scene_id": "scene_002",
    "duration_seconds": 1.0,
    "visual_goal": "A spinning shape.",
    "objects": [
        {"asset_id": "obj1", "geometry": "cube", "color": "#df1377", "scale": 1.0}
    ],
}


class FakeLibrary(AssetLibrary):
    """Stub library: writes fake files instead of running generators."""

    VALID_PNG_B64 = (
        "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAACXBIWXMAAAABAAAAAQBPJcTWAAAA"
        "hElEQVR4nGPUa+qK+CZp5PZVysjtL4egBAOJgIX5x/sXzD8+vGD5/uElWQYANQINeP8ShBkYFEnV"
        "D3bBS5bvYAwy6AWprmABEZR4A2wAJd6AuYBsb7DAGOR6A24Aud5AdgFZ3mBB5pDjDRQDyPEGugtI"
        "9gYLugCp3sAwgFRvYHMBSd4AAJyMn6nEhEaQAAAAAElFTkSuQmCC"
    )

    def __init__(self, fail_types: set[str] | None = None, tmp: Path | None = None):
        super().__init__()
        self.fail_types = fail_types or set()
        self.tmp = tmp or Path("/tmp")
        self.generate_calls: list[str] = []

    def _generate(self, request: AssetRequest, output: Path) -> None:
        import base64

        self.generate_calls.append(request.type)
        if request.type in self.fail_types:
            raise RuntimeError(f"simulated {request.type} failure")
        output.parent.mkdir(parents=True, exist_ok=True)
        if request.type == "geometry":
            output.write_bytes(b"BLENDER" + b"\x00" * 32)
        else:
            output.write_bytes(base64.b64decode(self.VALID_PNG_B64))


class TestCollectRequests:
    def test_typography_yields_background(self):
        requests = collect_requests(_spec([TYPO]))
        assert len(requests) == 1
        assert requests[0].type == "background"
        assert requests[0].key["style"] == "gradient"
        assert requests[0].scene_ids == ["scene_001"]

    def test_blender_yields_geometry_per_object(self):
        requests = collect_requests(_spec([BLENDER]))
        assert len(requests) == 1
        assert requests[0].type == "geometry"
        assert requests[0].key["geometry"] == "cube"

    def test_identical_assets_deduplicated(self):
        second_typo = dict(TYPO, scene_id="scene_003")
        requests = collect_requests(_spec([TYPO, second_typo]))
        assert len(requests) == 1
        assert sorted(requests[0].scene_ids) == ["scene_001", "scene_003"]


class TestPlanner:
    def test_plan_produces_manifest_with_provenance(self, tmp_path: Path):
        library = FakeLibrary(tmp=tmp_path)
        manifest = plan_job_assets(_spec([TYPO, BLENDER]), "job_1", tmp_path, library)
        assert [a["type"] for a in manifest["assets"]] == ["background", "geometry"]
        entry = manifest["assets"][1]
        assert entry["source"] == "procedural_blender"
        assert entry["license"] == "original_generated_asset"
        assert entry["scene_ids"] == ["scene_002"]
        assert entry["status"] == "validated"
        assert (tmp_path / "assets" / "manifest.json").exists()

    def test_missing_asset_detected_before_render(self, tmp_path: Path):
        library = FakeLibrary(fail_types={"geometry"}, tmp=tmp_path)
        with pytest.raises(AssetError, match="after 3 attempts"):
            plan_job_assets(_spec([BLENDER]), "job_2", tmp_path, library)
        assert library.generate_calls.count("geometry") == 3
        rejected = library.repo.list()
        assert all(a.status == "rejected" for a in rejected)

    def test_transient_failure_recovered_on_retry(self, tmp_path: Path):
        library = FakeLibrary(tmp=tmp_path)
        real_generate = library._generate
        state = {"n": 0}

        def flaky(request, output):
            state["n"] += 1
            if state["n"] == 1 and request.type == "background":
                raise RuntimeError("one bad frame")
            real_generate(request, output)

        library._generate = flaky
        manifest = plan_job_assets(_spec([TYPO]), "job_3", tmp_path, library)
        assert manifest["assets"][0]["status"] == "validated"

    def test_library_reuse_across_jobs(self, tmp_path: Path):
        library = FakeLibrary(tmp=tmp_path)
        plan_job_assets(_spec([TYPO]), "job_4", tmp_path, library)
        calls_after_first = len(library.generate_calls)
        plan_job_assets(_spec([TYPO, dict(TYPO, scene_id="scene_009")]), "job_5", tmp_path, library)
        assert len(library.generate_calls) == calls_after_first
        reused = library.repo.get_by_input_hash(
            collect_requests(_spec([TYPO]))[0].input_hash
        )
        assert sorted(reused.scene_ids) == ["scene_001", "scene_009"]


class TestLibrary:
    def test_image_without_provider_is_permanent(self, tmp_path: Path, monkeypatch):
        import engine.assets.library as library_module

        monkeypatch.setattr(library_module, "get_settings", lambda: type(
            "S", (), {
                "assets_dir": str(tmp_path / "assets"),
                "assets_max_file_bytes": 50_000_000,
            }
        )())
        library = AssetLibrary(image_provider=None)
        request = AssetRequest(type="image", key={"size": "1024x1024"}, prompt="a thing")
        with pytest.raises(AssetCapabilityError, match="No image provider"):
            library.resolve(request, job_id="job_6")
        record = library.repo.get_by_input_hash(request.input_hash)
        assert record.status == "rejected"

    def test_rejected_file_can_be_regenerated(self, tmp_path: Path, monkeypatch):
        import engine.assets.library as library_module

        monkeypatch.setattr(library_module, "get_settings", lambda: type(
            "S", (), {
                "assets_dir": str(tmp_path / "assets"),
                "assets_max_file_bytes": 50_000_000,
            }
        )())
        library = FakeLibrary(fail_types={"geometry"}, tmp=tmp_path)
        request = collect_requests(_spec([BLENDER]))[0]
        with pytest.raises(AssetError):
            library.resolve(request, job_id="job_7")

        library.fail_types = set()
        asset = library.resolve(request, job_id="job_7")
        assert asset.status == "validated"
        assert Path(asset.file).read_bytes().startswith(b"BLENDER")
