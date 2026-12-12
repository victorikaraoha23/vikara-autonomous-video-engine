"""Job directory path resolution for subprocess-safe renders."""

from pathlib import Path

from engine.config import get_settings
from engine.rendering.remotion_renderer import job_dir


def test_job_dir_is_absolute():
    settings = get_settings()
    resolved = job_dir("some-job")
    assert resolved.is_absolute()
    assert resolved == Path(settings.renders_dir).resolve() / "some-job"
