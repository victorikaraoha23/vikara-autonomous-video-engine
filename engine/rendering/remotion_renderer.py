from __future__ import annotations

import hashlib
import json
import logging
import subprocess
from pathlib import Path

from engine.animation.families import REMOTION_FAMILY_TYPES
from engine.animation.scene_spec import Scene, TypographyScene
from engine.animation.timeline import TimelineEntry
from engine.config import get_settings

logger = logging.getLogger(__name__)


def remotion_project_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "remotion"


def job_dir(job_id: str) -> Path:
    return Path(get_settings().renders_dir) / job_id


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def remotion_version() -> str:
    try:
        package_json = remotion_project_dir() / "package.json"
        return json.loads(package_json.read_text(encoding="utf-8")).get("version", "unknown")
    except (OSError, json.JSONDecodeError, TypeError):
        return "unknown"


def _run_remotion(command: list[str]) -> None:
    from engine.rendering.blender_renderer import _render_env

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
    if scene.type in REMOTION_FAMILY_TYPES:
        return "FamilyScene"
    raise ValueError(f"Scene {scene.scene_id} is not a Remotion scene")


def render_remotion_scene(
    scene: Scene,
    entry: TimelineEntry,
    spec_meta: dict,
    output_path: Path,
) -> Path:
    """Render one validated 2D scene via its composition."""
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
        extra={"extra": {"scene_id": scene.scene_id, "frames": entry.duration_frames}},
    )
    _run_remotion(
        [
            "npx", "remotion", "render", "src/index.ts", composition,
            str(output_path), "--props", str(props_path), "--log", "error",
            "--crf", "16",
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
) -> Path:
    """Backwards-compatible alias for the legacy typography composition."""
    return render_remotion_scene(scene, entry, spec_meta, output_path)
