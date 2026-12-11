import pytest
from pydantic import ValidationError

from engine.animation.families import AtmosphericMetaphorScene
from engine.animation.scene_spec import BlenderScene, VideoSpec
from engine.animation.timeline import TimelineEntry
from engine.rendering import pipeline as render_pipeline
from engine.rendering.pipeline import ensure_blender_renderable, render_scene_clip


def blender_scene(**overrides) -> BlenderScene:
    payload = {
        "scene_id": "scene_blender1",
        "duration_seconds": 4.0,
        "visual_goal": "A looping torus knot circling a dim light",
        "objects": [{"asset_id": "obj_loop"}],
    }
    payload.update(overrides)
    return BlenderScene(**payload)


def fallback_scene(**overrides) -> AtmosphericMetaphorScene:
    payload = {
        "scene_id": "scene_fallback1",
        "duration_seconds": 6.0,
        "label": "The loop continues",
        "motif": "orbit",
    }
    payload.update(overrides)
    return AtmosphericMetaphorScene(**payload)


def timeline_entry(scene: BlenderScene, fps: int = 30) -> TimelineEntry:
    frames = int(scene.duration_seconds * fps)
    return TimelineEntry(
        scene_id=scene.scene_id,
        scene_type=scene.type,
        start_frame=0,
        end_frame=frames,
        duration_frames=frames,
    )


class TestFallbackSceneContract:
    def test_fallback_scene_derives_fallback_family(self):
        scene = blender_scene(fallback_scene=fallback_scene())
        assert scene.fallback_family == "atmospheric_metaphor"

    def test_matching_fallback_family_accepted(self):
        scene = blender_scene(fallback_family="atmospheric_metaphor", fallback_scene=fallback_scene())
        assert scene.fallback_family == "atmospheric_metaphor"

    def test_mismatched_fallback_family_rejected(self):
        with pytest.raises(ValidationError, match="must match fallback_scene.type"):
            blender_scene(fallback_family="infographic", fallback_scene=fallback_scene())

    def test_fallback_scene_missing_keeps_family_none(self):
        assert blender_scene().fallback_scene is None
        assert blender_scene().fallback_family is None

    def test_blender_scene_rejected_as_fallback(self):
        nested = blender_scene()
        with pytest.raises(ValidationError):
            blender_scene(fallback_scene=nested)


class TestRenderSceneClip:
    def test_blender_scene_without_fallback_reraises(self, monkeypatch):
        def boom(*args, **kwargs):
            raise RuntimeError("Blender crashed")

        monkeypatch.setattr(render_pipeline, "render_blender_scene", boom)
        scene = blender_scene()
        with pytest.raises(RuntimeError, match="Blender crashed"):
            render_scene_clip(scene, timeline_entry(scene), {"width": 100, "height": 100, "fps": 30}, None)

    def test_blender_failure_uses_declared_fallback(self, monkeypatch, tmp_path):
        def boom(*args, **kwargs):
            raise RuntimeError("Blender crashed badly")

        captured = {}

        def fake_remotion(scene, entry, meta, output_path, profile="standard"):
            captured["scene"] = scene
            captured["entry"] = entry
            return output_path

        monkeypatch.setattr(render_pipeline, "render_blender_scene", boom)
        monkeypatch.setattr(render_pipeline, "render_remotion_scene", fake_remotion)
        scene = blender_scene(fallback_scene=fallback_scene())
        raw_clip = tmp_path / "scene_blender1.mp4"
        result = render_scene_clip(
            scene, timeline_entry(scene), {"width": 100, "height": 100, "fps": 30}, raw_clip
        )
        assert "blender-fallback" in result["renderer"]
        assert result["fallback_from"] == "blender_3d"
        assert "Blender crashed badly" in result["fallback_reason"]
        assert result["clip"] == str(raw_clip)
        assert captured["scene"].scene_id == "scene_blender1"
        assert captured["scene"].duration_seconds == 4.0
        assert captured["scene"].label == "The loop continues"
        assert captured["entry"].duration_frames == 120

    def test_family_scene_dispatches_to_remotion(self, monkeypatch, tmp_path):
        captured = {}

        def fake_remotion(scene, entry, meta, output_path, profile="standard"):
            captured["scene"] = scene
            return output_path

        monkeypatch.setattr(render_pipeline, "render_remotion_scene", fake_remotion)
        scene = fallback_scene(scene_id="scene_family1", duration_seconds=3.0)
        result = render_scene_clip(
            scene, timeline_entry(scene), {"width": 100, "height": 100, "fps": 30}, tmp_path / "out.mp4"
        )
        assert result["renderer"] == f"remotion-{render_pipeline.remotion_version()}"
        assert captured["scene"].scene_id == "scene_family1"


class TestBlenderPreflight:
    def test_preflight_passes_without_blender_scenes(self, monkeypatch):
        monkeypatch.setattr(render_pipeline, "blender_available", lambda: False)
        spec = VideoSpec(fps=30, width=1080, height=1920, scenes=[fallback_scene()])
        ensure_blender_renderable(spec)

    def test_preflight_blocks_unprotected_blender_when_unavailable(self, monkeypatch):
        monkeypatch.setattr(render_pipeline, "blender_available", lambda: False)
        spec = VideoSpec(
            fps=30,
            width=1080,
            height=1920,
            scenes=[blender_scene(scene_id="scene_risky1"), fallback_scene()],
        )
        with pytest.raises(RuntimeError, match="scene_risky1"):
            ensure_blender_renderable(spec)

    def test_preflight_allows_protected_blender_when_unavailable(self, monkeypatch):
        monkeypatch.setattr(render_pipeline, "blender_available", lambda: False)
        spec = VideoSpec(
            fps=30,
            width=1080,
            height=1920,
            scenes=[blender_scene(fallback_scene=fallback_scene())],
        )
        ensure_blender_renderable(spec)

    def test_preflight_allows_unprotected_blender_when_available(self, monkeypatch):
        monkeypatch.setattr(render_pipeline, "blender_available", lambda: True)
        spec = VideoSpec(fps=30, width=1080, height=1920, scenes=[blender_scene()])
        ensure_blender_renderable(spec)
