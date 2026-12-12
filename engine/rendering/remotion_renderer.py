from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path

from engine.animation.families import REMOTION_FAMILY_TYPES
from engine.animation.scene_spec import Scene, TypographyScene
from engine.animation.timeline import TimelineEntry
from engine.config import get_settings
from engine.rendering.profiles import profile_settings

logger = logging.getLogger(__name__)

_BUNDLE_LOCK = threading.Lock()
_BUNDLE_CACHE: dict[str, Path] = {}
_BUNDLE_KEEP = 2


def remotion_project_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "remotion"


def job_dir(job_id: str) -> Path:
    # Resolve against the process CWD: Remotion runs as a subprocess with a
    # different working directory, so relative renders_dir values would break
    # --props and output paths passed to the CLI.
    return (Path(get_settings().renders_dir).resolve()) / job_id


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_digest() -> str:
    """Content digest of everything that affects the Remotion bundle."""
    project = remotion_project_dir()
    digest = hashlib.sha256()
    for relative in ("package.json", "tsconfig.json"):
        path = project / relative
        if path.exists():
            digest.update(relative.encode())
            digest.update(_sha256(path).encode())
    for folder in ("src", "public"):
        base = project / folder
        for path in sorted(base.rglob("*")):
            if path.is_file():
                digest.update(str(path.relative_to(project)).encode())
                digest.update(_sha256(path).encode())
    return digest.hexdigest()[:16]


def bundle_dir() -> Path:
    """Absolute: remotion subprocesses run with the project dir as cwd."""
    return Path(get_settings().data_dir).resolve() / "bundles"


def prepare_bundle() -> Path:
    """Bundle the Remotion project once per source state and reuse it.

    Without this, every scene render re-runs webpack on the whole project.
    The bundle is keyed by a content digest of src/, public/, and the package
    manifests, so code changes produce a new bundle automatically.
    """
    key = _source_digest()
    with _BUNDLE_LOCK:
        cached = _BUNDLE_CACHE.get(key)
        if cached is not None and cached.exists():
            return cached
        target = bundle_dir() / f"bundle-{key}"
        if not (target.exists() and any(target.iterdir())):
            target.parent.mkdir(parents=True, exist_ok=True)
            staging = target.parent / f".staging-{key}"
            shutil.rmtree(staging, ignore_errors=True)
            started = time.perf_counter()
            _run_remotion(
                ["npx", "remotion", "bundle", "src/index.ts", "--out-dir", str(staging), "--log", "error"]
            )
            staging.replace(target)
            logger.info(
                "Remotion bundle prepared",
                extra={"extra": {"bundle": target.name, "seconds": round(time.perf_counter() - started, 3)}},
            )
            _prune_bundles(target.parent, keep=_BUNDLE_KEEP)
        _BUNDLE_CACHE[key] = target
        return target


def _prune_bundles(bundles_dir: Path, keep: int) -> None:
    bundles = sorted(
        (path for path in bundles_dir.glob("bundle-*") if path.is_dir()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for stale in bundles[keep:]:
        shutil.rmtree(stale, ignore_errors=True)


def remotion_version() -> str:
    try:
        package_json = remotion_project_dir() / "package.json"
        return json.loads(package_json.read_text(encoding="utf-8")).get("version", "unknown")
    except (OSError, json.JSONDecodeError, TypeError):
        return "unknown"


def _render_env():
    from engine.rendering.blender_renderer import _render_env as build_env

    return build_env()


def _run_remotion(command: list[str]) -> None:
    result = subprocess.run(
        command, check=False, cwd=remotion_project_dir(), capture_output=True, text=True,
        timeout=get_settings().render_timeout_seconds, env=_render_env(),
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout)[-5000:])


def composition_for(scene: Scene) -> str:
    """Map a validated scene to its Remotion composition id."""
    if isinstance(scene, TypographyScene):
        return "SceneClip"
    if getattr(scene, "type", None) == "documentary_vignette":
        return "DocumentaryScene"
    if scene.type in REMOTION_FAMILY_TYPES:
        return "FamilyScene"
    raise ValueError(f"Scene {scene.scene_id} is not a Remotion scene")


def _render_flags(profile: str) -> list[str]:
    settings = profile_settings(profile)
    return [
        "--crf", settings["crf"],
        "--scale", settings["scale"],
        "--jpeg-quality", settings["jpeg_quality"],
    ]


def render_remotion_scene(
    scene: Scene,
    entry: TimelineEntry,
    spec_meta: dict,
    output_path: Path,
    profile: str = "standard",
) -> Path:
    """Render one validated 2D scene via its composition, reusing the bundle."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    composition = composition_for(scene)
    props_path = output_path.parent / f"{scene.scene_id}_props.json"
    props_path.write_text(
        json.dumps(
            {
                "scene": scene.model_dump(),
                "fps": spec_meta["fps"],
                "width": spec_meta["width"],
                "height": spec_meta["height"],
            }
        ),
        encoding="utf-8",
    )
    logger.info(
        "Rendering Remotion scene",
        extra={"extra": {"scene_id": scene.scene_id, "frames": entry.duration_frames, "profile": profile}},
    )
    flags = _render_flags(profile)
    bundle_path: Path | None = None
    if get_settings().render_bundle_cache:
        try:
            bundle_path = prepare_bundle()
        except Exception:
            logger.exception("Bundle preparation failed; rendering from entry point")
            bundle_path = None
    entry_point = str(bundle_path) if bundle_path is not None else "src/index.ts"
    try:
        _run_remotion(
            [
                "npx", "remotion", "render", entry_point, composition,
                str(output_path), "--props", str(props_path), "--log", "error",
                *flags,
            ]
        )
    except RuntimeError:
        if bundle_path is None:
            raise
        logger.warning(
            "Bundle render failed; retrying from entry point",
            extra={"extra": {"scene_id": scene.scene_id}},
        )
        _run_remotion(
            [
                "npx", "remotion", "render", "src/index.ts", composition,
                str(output_path), "--props", str(props_path), "--log", "error",
                *flags,
            ]
        )
    if not output_path.exists():
        raise RuntimeError(f"Remotion produced no output for {scene.scene_id}")
    return output_path


def render_typography_scene(
    scene: TypographyScene,
    entry: TimelineEntry,
    spec_meta: dict,
    output_path: Path,
    profile: str = "standard",
) -> Path:
    """Backwards-compatible alias for the legacy typography composition."""
    return render_remotion_scene(scene, entry, spec_meta, output_path, profile)
