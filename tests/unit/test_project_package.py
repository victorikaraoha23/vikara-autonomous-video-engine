from __future__ import annotations

import io
import json
import stat
import zipfile

import pytest

from engine.projects.package import ProjectPackageError, validate_project_archive


def make_archive(manifest: dict | None = None, extra: dict[str, bytes] | None = None) -> bytes:
    payload = manifest or {
        "schema_version": "1.0",
        "project_id": "loop-lore-overthinking",
        "project_version": 1,
        "runtime_profile": "loop-lore-v1",
        "entry_point": "src/index.ts",
        "composition_id": "LoopLoreMain",
        "render": {
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "duration_in_frames": 540,
            "quality_profile": "production",
        },
        "audio": [{"path": "audio/narration.wav", "type": "narration", "start_frame": 0, "gain": 1.0}],
        "captions": {"path": "captions/subtitles.srt", "format": "srt"},
    }
    files = {
        "manifest.json": json.dumps(payload).encode(),
        "src/index.ts": b"registerRoot(() => null);",
        "audio/narration.wav": b"RIFF0000WAVE",
        "captions/subtitles.srt": b"1\n00:00:00,000 --> 00:00:01,000\nHello\n",
    }
    files.update(extra or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zipped:
        for name, content in files.items():
            zipped.writestr(name, content)
    return buffer.getvalue()


def test_valid_project_archive_returns_manifest_and_digest():
    result = validate_project_archive(make_archive())
    assert result.manifest.project_id == "loop-lore-overthinking"
    assert result.manifest.render.duration_in_frames == 540
    assert len(result.archive_sha256) == 64
    assert "src/index.ts" in result.files


@pytest.mark.parametrize("bad_path", ["../escape.ts", "/absolute.ts", "src/../../escape.ts", ".env", "src\\evil.ts"])
def test_rejects_unsafe_paths(bad_path: str):
    with pytest.raises(ProjectPackageError):
        validate_project_archive(make_archive(extra={bad_path: b"bad"}))


def test_rejects_package_controlled_dependency_manifest():
    with pytest.raises(ProjectPackageError, match="forbidden"):
        validate_project_archive(make_archive(extra={"package.json": b'{"scripts":{}}'}))


def test_rejects_missing_entry_point():
    archive = make_archive(extra={"src/index.ts": b""})
    # Rebuild a valid ZIP without the required entry point.
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive)) as source, zipfile.ZipFile(buffer, "w") as target:
        for item in source.infolist():
            if item.filename != "src/index.ts":
                target.writestr(item, source.read(item.filename))
    with pytest.raises(ProjectPackageError, match="src/index.ts"):
        validate_project_archive(buffer.getvalue())


def test_rejects_manifest_reference_to_missing_audio():
    manifest = {
        "schema_version": "1.0",
        "project_id": "loop-lore-overthinking",
        "project_version": 1,
        "runtime_profile": "loop-lore-v1",
        "entry_point": "src/index.ts",
        "composition_id": "LoopLoreMain",
        "render": {"width": 1080, "height": 1920, "fps": 30, "duration_in_frames": 540},
        "audio": [{"path": "audio/not-present.wav", "type": "narration"}],
    }
    with pytest.raises(ProjectPackageError, match="missing package file"):
        validate_project_archive(make_archive(manifest=manifest))


def test_rejects_invalid_manifest_runtime_profile():
    manifest = {
        "schema_version": "1.0",
        "project_id": "loop-lore-overthinking",
        "project_version": 1,
        "runtime_profile": "install-anything",
        "entry_point": "src/index.ts",
        "composition_id": "LoopLoreMain",
        "render": {"width": 1080, "height": 1920, "fps": 30, "duration_in_frames": 540},
    }
    with pytest.raises(ProjectPackageError, match="Invalid project manifest"):
        validate_project_archive(make_archive(manifest=manifest))


def test_rejects_audio_track_with_non_audio_extension():
    manifest = {
        "schema_version": "1.0",
        "project_id": "loop-lore-overthinking",
        "project_version": 1,
        "runtime_profile": "loop-lore-v1",
        "entry_point": "src/index.ts",
        "composition_id": "LoopLoreMain",
        "render": {"width": 1080, "height": 1920, "fps": 30, "duration_in_frames": 540},
        "audio": [{"path": "audio/track.png", "type": "narration"}],
    }
    with pytest.raises(ProjectPackageError, match="Invalid project manifest"):
        validate_project_archive(make_archive(manifest=manifest))


def test_rejects_caption_format_extension_mismatch():
    manifest = {
        "schema_version": "1.0",
        "project_id": "loop-lore-overthinking",
        "project_version": 1,
        "runtime_profile": "loop-lore-v1",
        "entry_point": "src/index.ts",
        "composition_id": "LoopLoreMain",
        "render": {"width": 1080, "height": 1920, "fps": 30, "duration_in_frames": 540},
        "captions": {"path": "captions/subtitles.vtt", "format": "srt"},
    }
    with pytest.raises(ProjectPackageError, match="Invalid project manifest"):
        validate_project_archive(make_archive(manifest=manifest))


def test_rejects_bundled_node_modules():
    with pytest.raises(ProjectPackageError, match="dependency directories"):
        validate_project_archive(make_archive(extra={"node_modules/react/index.js": b"module.exports = {};"}))


def test_rejects_symbolic_link_entries():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zipped:
        zipped.writestr("manifest.json", json.dumps({
            "schema_version": "1.0",
            "project_id": "loop-lore-overthinking",
            "project_version": 1,
            "runtime_profile": "loop-lore-v1",
            "entry_point": "src/index.ts",
            "composition_id": "LoopLoreMain",
            "render": {"width": 1080, "height": 1920, "fps": 30, "duration_in_frames": 540},
        }))
        zipped.writestr("src/index.ts", "registerRoot(() => null);")
        link = zipfile.ZipInfo("src/link.ts")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        zipped.writestr(link, "index.ts")
    with pytest.raises(ProjectPackageError, match="Symbolic links"):
        validate_project_archive(buffer.getvalue())
