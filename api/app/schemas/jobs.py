from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from engine.animation.scene_spec import VideoSpec, SUPPORTED_FPS


class CreateJobRequest(BaseModel):
    brief: str | None = Field(default=None, min_length=10, max_length=4000)
    script: str | None = Field(default=None, min_length=10, max_length=12000)
    narration_script: str | None = Field(default=None, min_length=10, max_length=12000)
    spec: VideoSpec | None = None
    width: int = Field(default=1080, ge=64, le=4096)
    height: int = Field(default=1920, ge=64, le=4096)
    fps: int = Field(default=30)
    target_seconds: float = Field(default=30.0, gt=0, le=600)
    include_music: bool = Field(default=True)
    include_captions: bool = Field(default=True)
    quality_profile: Literal["preview", "standard", "production"] = "production"
    title: str | None = Field(default=None, max_length=120)
    idempotency_key: str | None = Field(default=None, max_length=128)
    callback_url: str | None = Field(
        default=None,
        max_length=2048,
        description="HTTPS webhook URL that receives a signed callback on terminal job states.",
    )

    @model_validator(mode="after")
    def require_single_input(self) -> CreateJobRequest:
        provided = [
            name
            for name, value in (
                ("brief", self.brief),
                ("script", self.script),
                ("spec", self.spec),
            )
            if value is not None
        ]
        if len(provided) != 1:
            raise ValueError("Provide exactly one of 'brief', 'script', or 'spec'")
        return self

    @model_validator(mode="after")
    def validate_spec_narration(self) -> CreateJobRequest:
        if self.narration_script is not None and self.spec is None:
            raise ValueError("'narration_script' is only valid with a prebuilt 'spec'; use 'script' for AI-directed jobs")
        return self

    @model_validator(mode="after")
    def check_fps(self) -> CreateJobRequest:
        if self.fps not in SUPPORTED_FPS:
            raise ValueError(f"fps must be one of {sorted(SUPPORTED_FPS)}")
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
    cancel_requested: bool = False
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
