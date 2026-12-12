from datetime import UTC, datetime
from pathlib import Path

from engine.projects.runner import (
    ProjectRunner,
    RunnerArtifacts,
    RunnerExecutionResult,
    RunnerHandle,
    RunnerLimits,
    RunnerRequest,
)


class FakeRunner:
    def submit(self, request: RunnerRequest) -> RunnerHandle:
        return RunnerHandle(provider="fake", execution_id=request.attempt_id)

    def poll(self, handle: RunnerHandle) -> RunnerExecutionResult | None:
        return RunnerExecutionResult(
            status="succeeded",
            exit_code=0,
            started_at=datetime.now(UTC),
            finished_at=datetime.now(UTC),
        )

    def collect(self, handle: RunnerHandle, destination: Path) -> RunnerArtifacts:
        return RunnerArtifacts(video=destination / "video.mp4")

    def cancel(self, handle: RunnerHandle) -> None:
        return None


def test_fake_runner_satisfies_project_runner_contract(tmp_path: Path):
    runner: ProjectRunner = FakeRunner()
    request = RunnerRequest(
        job_id="job-123",
        attempt_id="attempt-1",
        archive_path=tmp_path / "project.zip",
        runtime_profile="loop-lore-v1",
        limits=RunnerLimits(),
    )

    handle = runner.submit(request)
    result = runner.poll(handle)
    artifacts = runner.collect(handle, tmp_path / "output")

    assert handle.provider == "fake"
    assert result is not None and result.status == "succeeded"
    assert artifacts.video == tmp_path / "output" / "video.mp4"
    runner.cancel(handle)
