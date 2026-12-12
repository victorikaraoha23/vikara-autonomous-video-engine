from __future__ import annotations

import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_FILES = 500
MAX_ENTRIES = 1000
MAX_COMPRESSION_RATIO = 100
ALLOWED_EXTENSIONS = {
    ".ts", ".tsx", ".js", ".jsx", ".json", ".css", ".svg",
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".woff", ".woff2", ".ttf", ".otf",
    ".wav", ".mp3", ".m4a", ".aac", ".ogg",
    ".srt", ".vtt",
}
FORBIDDEN_PATH_PARTS = {"node_modules", ".git", "__pycache__"}
FORBIDDEN_NAMES = {
    "package.json", "package-lock.json", "npm-shrinkwrap.json",
    "yarn.lock", "pnpm-lock.yaml", "dockerfile", "docker-compose.yml",
}
PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
COMPOSITION_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")


class ProjectPackageError(ValueError):
    """Raised when a submitted project archive violates the package contract."""


class ProjectAudioTrack(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=240)
    type: Literal["narration", "music", "sfx"]
    start_frame: int = Field(default=0, ge=0, le=216000)
    gain: float = Field(default=1.0, ge=0.0, le=2.0)

    @field_validator("path")
    @classmethod
    def validate_audio_extension(cls, value: str) -> str:
        if PurePosixPath(value).suffix.lower() not in {".wav", ".mp3", ".m4a", ".aac", ".ogg"}:
            raise ValueError("audio track path must use a supported audio extension")
        return value


class ProjectCaptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=240)
    format: Literal["srt", "vtt"]

    @model_validator(mode="after")
    def validate_caption_extension(self) -> ProjectCaptions:
        if PurePosixPath(self.path).suffix.lower() != f".{self.format}":
            raise ValueError("caption path extension must match its declared format")
        return self


class ProjectRenderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    width: int = Field(ge=360, le=2160)
    height: int = Field(ge=360, le=3840)
    fps: Literal[24, 25, 30, 50, 60]
    duration_in_frames: int = Field(ge=1, le=216000)
    quality_profile: Literal["preview", "standard", "production"] = "production"

    @model_validator(mode="after")
    def validate_duration(self) -> ProjectRenderSettings:
        if self.duration_in_frames / self.fps > 3600:
            raise ValueError("Project duration cannot exceed 60 minutes")
        return self


class ProjectManifest(BaseModel):
    """Versioned, data-only declaration for an agent-authored Remotion project."""

    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: Literal["1.0"]
    project_id: str = Field(min_length=3, max_length=64)
    project_version: int = Field(ge=1, le=1000000)
    runtime_profile: Literal["loop-lore-v1"]
    entry_point: Literal["src/index.ts", "src/index.tsx"]
    composition_id: str = Field(min_length=1, max_length=64)
    render: ProjectRenderSettings
    audio: list[ProjectAudioTrack] = Field(default_factory=list, max_length=64)
    captions: ProjectCaptions | None = None

    @field_validator("project_id")
    @classmethod
    def validate_project_id(cls, value: str) -> str:
        if not PROJECT_ID_RE.fullmatch(value):
            raise ValueError("project_id must be lowercase kebab-case")
        return value

    @field_validator("composition_id")
    @classmethod
    def validate_composition_id(cls, value: str) -> str:
        if not COMPOSITION_ID_RE.fullmatch(value):
            raise ValueError("composition_id contains unsupported characters")
        return value


class ValidatedProjectPackage(BaseModel):
    manifest: ProjectManifest
    archive_sha256: str
    files: tuple[str, ...]
    uncompressed_bytes: int


def _validate_relative_path(value: str) -> str:
    if not value or "\\" in value or value.startswith("/"):
        raise ProjectPackageError(f"Invalid package path: {value!r}")
    raw_parts = value.split("/")
    if any(part in {"", ".", ".."} for part in raw_parts):
        raise ProjectPackageError(f"Invalid package path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or ":" in raw_parts[0]:
        raise ProjectPackageError(f"Absolute or drive-qualified path is not allowed: {value!r}")
    if any(part.startswith(".") for part in raw_parts):
        raise ProjectPackageError(f"Hidden paths are not allowed: {value!r}")
    if any(part.lower() in FORBIDDEN_PATH_PARTS for part in raw_parts):
        raise ProjectPackageError(f"dependency directories are forbidden: {value!r}")
    if path.name.lower() in FORBIDDEN_NAMES:
        raise ProjectPackageError(f"Package-controlled dependency/runtime file is forbidden: {value!r}")
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ProjectPackageError(f"Unsupported file type: {value!r}")
    return path.as_posix()


def validate_project_archive(archive: bytes) -> ValidatedProjectPackage:
    """Validate ZIP structure and manifest without extracting or executing content."""
    if not archive:
        raise ProjectPackageError("Project archive is empty")
    if len(archive) > MAX_ARCHIVE_BYTES:
        raise ProjectPackageError("Compressed project archive exceeds the 100 MiB limit")

    digest = hashlib.sha256(archive).hexdigest()
    try:
        zipped = zipfile.ZipFile(io.BytesIO(archive))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ProjectPackageError("Upload is not a valid ZIP archive") from exc

    with zipped:
        infos = zipped.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ProjectPackageError(f"Project contains more than {MAX_ENTRIES} ZIP entries")

        seen: set[str] = set()
        file_sizes: dict[str, int] = {}
        total_uncompressed = 0
        file_count = 0

        for info in infos:
            is_directory = info.is_dir()
            raw_name = info.filename[:-1] if is_directory and info.filename.endswith("/") else info.filename
            if not raw_name:
                raise ProjectPackageError("ZIP contains an empty path")
            raw_parts = raw_name.split("/")
            if any(part in {"", ".", ".."} for part in raw_parts):
                raise ProjectPackageError(f"Invalid archive path: {info.filename!r}")
            if any(part.startswith(".") for part in raw_parts):
                raise ProjectPackageError(f"Hidden paths are not allowed: {info.filename!r}")

            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ProjectPackageError(f"Symbolic links are not allowed: {info.filename}")
            if is_directory:
                continue

            name = _validate_relative_path(info.filename)
            if name in seen:
                raise ProjectPackageError(f"Duplicate archive path: {name}")
            seen.add(name)
            file_count += 1

            if info.flag_bits & 0x1:
                raise ProjectPackageError(f"Encrypted ZIP entries are not allowed: {name}")
            if info.file_size > MAX_FILE_BYTES:
                raise ProjectPackageError(f"File exceeds 100 MiB limit: {name}")
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
                raise ProjectPackageError("Uncompressed project exceeds the 500 MiB limit")
            if info.file_size and info.compress_size == 0:
                raise ProjectPackageError(f"Invalid compressed size: {name}")
            if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
                raise ProjectPackageError(f"Suspicious compression ratio: {name}")
            file_sizes[name] = info.file_size

        if file_count > MAX_FILES:
            raise ProjectPackageError(f"Project contains more than {MAX_FILES} files")
        if "manifest.json" not in seen:
            raise ProjectPackageError("Project archive must contain manifest.json")
        if file_sizes["manifest.json"] > MAX_MANIFEST_BYTES:
            raise ProjectPackageError("manifest.json exceeds the 1 MiB limit")
        if "src/index.ts" not in seen and "src/index.tsx" not in seen:
            raise ProjectPackageError("Project archive must contain src/index.ts or src/index.tsx")

        try:
            manifest_data = json.loads(zipped.read("manifest.json"))
            manifest = ProjectManifest.model_validate(manifest_data)
        except (ValueError, UnicodeDecodeError, RuntimeError, zipfile.BadZipFile) as exc:
            raise ProjectPackageError(f"Invalid project manifest: {exc}") from exc

        required_paths = {manifest.entry_point}
        required_paths.update(track.path for track in manifest.audio)
        if manifest.captions is not None:
            required_paths.add(manifest.captions.path)

        for path in required_paths:
            normalized = _validate_relative_path(path)
            if normalized not in seen:
                raise ProjectPackageError(f"Manifest references missing package file: {normalized}")

        return ValidatedProjectPackage(
            manifest=manifest,
            archive_sha256=digest,
            files=tuple(sorted(seen)),
            uncompressed_bytes=total_uncompressed,
        )
