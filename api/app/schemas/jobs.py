from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from engine.animation.scene_spec import VideoSpec


class CreateJobRequest(BaseModel):
    script: str | None = Field(default=None, min_length=10, max_length=12000)
    spec: VideoSpec | None = None
    title: str = Field(default="A short story", max_length=120)
    idempotency_key: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def require_script_or_spec(self) -> CreateJobRequest:
        if self.spec is None and self.script is None:
            raise ValueError("Either 'script' or 'spec' must be provided")
        return self


class CreateJobResponse(BaseModel):
    job_id: str
    status: str
    progress: float
    status_url: str
    result_url: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    stage: str
    progress: float
    title: str
    scenes: list[str]
    error: str | None
    created_at: str | None
    updated_at: str | None
    completed_at: str | None
    attempts: int
    video_url: str | None = None


class JobEventResponse(BaseModel):
    job_id: str
    event: str
    stage: str | None
    status: str | None
    detail: dict | None
    created_at: str | None


class RetryJobResponse(BaseModel):
    job_id: str
    status: str
