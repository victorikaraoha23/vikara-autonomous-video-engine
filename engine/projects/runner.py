from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RunnerLimits:
    """Server-controlled resource limits for one isolated render attempt."""

    cpu_cores: float = 2.0
    memory_mib: int = 4096
    timeout_seconds: int = 900
    max_output_bytes: int = 500 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class RunnerRequest:
    """Trusted orchestration metadata passed to an execution provider."""

    job_id: str
    attempt_id: str
    archive_path: Path
    runtime_profile: str
    limits: RunnerLimits


@dataclass(frozen=True, slots=True)
class RunnerHandle:
    """Opaque provider reference; never expose it through the public API."""

    provider: str
    execution_id: str


@dataclass(frozen=True, slots=True)
class RunnerExecutionResult:
    status: Literal["succeeded", "failed", "cancelled"]
    exit_code: int | None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    stdout_tail: str = ""
    stderr_tail: str = ""


@dataclass(frozen=True, slots=True)
class RunnerArtifacts:
    video: Path
    thumbnail: Path | None = None
    captions: Path | None = None
    render_manifest: Path | None = None
    diagnostics: Path | None = None


class RunnerError(RuntimeError):
    """Base class for execution-provider failures."""


class RunnerUnavailableError(RunnerError):
    """Provider is temporarily unavailable; bounded retry may be appropriate."""


class RunnerPermanentError(RunnerError):
    """Request or project cannot be executed; retrying unchanged input will not help."""


@runtime_checkable
class ProjectRunner(Protocol):
    """Boundary between the trusted job manager and an isolated code executor.

    Implementations must never execute submitted project code in the API or
    orchestration process. Provider-specific IDs stay inside this boundary.
    """

    def submit(self, request: RunnerRequest) -> RunnerHandle:
        """Start an isolated attempt and return an opaque handle."""
        ...

    def poll(self, handle: RunnerHandle) -> RunnerExecutionResult | None:
        """Return None while running, otherwise the terminal execution result."""
        ...

    def collect(self, handle: RunnerHandle, destination: Path) -> RunnerArtifacts:
        """Copy only the fixed, validated output contract to destination."""
        ...

    def cancel(self, handle: RunnerHandle) -> None:
        """Terminate the active isolated attempt; safe to call more than once."""
        ...
