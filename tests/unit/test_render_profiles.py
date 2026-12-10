"""Render profile and Remotion bundle-reuse tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import engine.rendering.remotion_renderer as renderer
from engine.animation.scene_spec import TypographyScene
from engine.animation.timeline import TimelineEntry
from engine.rendering.profiles import (
    DEFAULT_PROFILE,
    RENDER_PROFILES,
    normalise_profile,
    profile_settings,
)


def scene() -> TypographyScene:
    return TypographyScene(scene_id="scene_001", duration_seconds=1.0, title="Profile test.")


def entry() -> TimelineEntry:
    return TimelineEntry(
        scene_id="scene_001",
        scene_type="remotion_typography",
        start_frame=0,
        end_frame=30,
        duration_frames=30,
    )


class TestProfiles:
    def test_known_profiles(self):
        for name in ("fast_preview", "standard", "high"):
            settings = profile_settings(name)
            assert set(settings) == {"crf", "scale", "jpeg_quality"}
        assert RENDER_PROFILES["standard"]["crf"] == "16"
        assert RENDER_PROFILES["fast_preview"]["scale"] == "0.5"
        assert int(RENDER_PROFILES["high"]["crf"]) < int(RENDER_PROFILES["standard"]["crf"])

    def test_unknown_profile_raises(self):
        with pytest.raises(ValueError, match="Unknown render profile"):
            profile_settings("ultra")

    def test_normalise_profile_accepts_valid(self):
        assert normalise_profile("fast_preview") == "fast_preview"
        assert normalise_profile("high") == "high"

    def test_normalise_profile_falls_back(self):
        assert normalise_profile("ultra") == DEFAULT_PROFILE
        assert normalise_profile(None) == DEFAULT_PROFILE
        assert normalise_profile(123) == DEFAULT_PROFILE
        assert normalise_profile("fast_preview", default="high") == "fast_preview"


class TestRenderFlags:
    def test_flags_per_profile(self):
        assert renderer._render_flags("standard") == [
            "--crf", "16", "--scale", "1", "--jpeg-quality", "80",
        ]
        assert renderer._render_flags("fast_preview") == [
            "--crf", "26", "--scale", "0.5", "--jpeg-quality", "60",
        ]


class TestBundleReuse:
    @pytest.fixture()
    def captured(self, monkeypatch, tmp_path):
        commands: list[list[str]] = []

        def fake_run(command: list[str]) -> None:
            commands.append(command)
            if "bundle" in command:
                out = Path(command[command.index("--log") - 1])
                out.mkdir(parents=True, exist_ok=True)
            else:
                output_path = Path(command[5])
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(b"fake-mp4")

        monkeypatch.setattr(renderer, "_run_remotion", fake_run)
        bundle_root = tmp_path / "bundles"
        bundle_root.mkdir()
        fake_bundle = bundle_root / "bundle-abc"
        fake_bundle.mkdir()
        monkeypatch.setattr(renderer, "prepare_bundle", lambda: fake_bundle)
        return commands

    def test_renders_from_bundle_with_profile_flags(self, captured, tmp_path):
        out = tmp_path / "scenes" / "scene_001.mp4"
        renderer.render_remotion_scene(
            scene(), entry(), {"fps": 30, "width": 320, "height": 568},
            out, profile="fast_preview",
        )
        assert len(captured) == 1
        command = captured[0]
        assert command[4] == "SceneClip"
        assert command[command.index("--crf") + 1] == "26"
        assert command[command.index("--scale") + 1] == "0.5"
        assert out.read_bytes() == b"fake-mp4"

    def test_falls_back_to_entry_point_on_bundle_failure(self, captured, monkeypatch, tmp_path):
        calls = {"n": 0}

        def flaky_run(command: list[str]) -> None:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("bundle render exploded")
            captured.append(command)
            Path(command[5]).write_bytes(b"fake-mp4")

        monkeypatch.setattr(renderer, "_run_remotion", flaky_run)
        out = tmp_path / "scenes" / "scene_001.mp4"
        renderer.render_remotion_scene(
            scene(), entry(), {"fps": 30, "width": 320, "height": 568}, out
        )
        assert calls["n"] == 2
        assert captured[0][3] == "src/index.ts"

    def test_source_digest_changes_with_source(self, monkeypatch, tmp_path):
        project = tmp_path / "remotion"
        (project / "src").mkdir(parents=True)
        (project / "package.json").write_text('{"version": "4"}', encoding="utf-8")
        (project / "src" / "index.ts").write_text("console.log(1);", encoding="utf-8")
        monkeypatch.setattr(renderer, "remotion_project_dir", lambda: project)
        before = renderer._source_digest()
        (project / "src" / "extra.ts").write_text("export const x = 1;", encoding="utf-8")
        after = renderer._source_digest()
        assert before != after
        assert len(before) == 16

    def test_props_file_written(self, captured, tmp_path):
        out = tmp_path / "scenes" / "scene_001.mp4"
        renderer.render_remotion_scene(
            scene(), entry(), {"fps": 30, "width": 320, "height": 568}, out
        )
        props = json.loads(
            (tmp_path / "scenes" / "scene_001_props.json").read_text(encoding="utf-8")
        )
        assert props["scene"]["scene_id"] == "scene_001"
        assert props["width"] == 320
