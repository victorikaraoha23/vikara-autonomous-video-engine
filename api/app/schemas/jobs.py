from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from engine.animation.scene_spec import VideoSpec


class CreateJobRequest(BaseModel):
    brief: str | None = Field(default=None, min_length=10, max_length=4000)
    script: str | None = Field(default=None, min_length=10, max_length=12000)
    spec: VideoSpec | None = None
    use_director: bool = Field(
        default=False,
        description="Storyboard a 'script' with the AI director instead of the deterministic splitter.",
    )
    width: int = Field(default=1920, ge=64, le=4096)
    height: int = Field(default=1080, ge=64, le=4096)
    fps: int = Field(default=30)
    target_seconds: float = Field(default=30.0, gt=0, le=600)
    include_music: bool = Field(
        default=True,
        description="Add a procedural music bed, ducked under narration.",
    )
    include_captions: bool = Field(
        default=True,
        description="Generate SRT and WebVTT captions from the narration.",
    )
    title: str = Field(default="A short story", max_length=120)
    idempotency_key: str | None = Field(default=None, max_length=128)
    callback_url: str | None = Field(
        default=None,
        max_length=2048,
        description="HTTPS webhook URL that receives a signed callback on every terminal job state.",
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
        if not provided:
            raise ValueError("Provide exactly one of 'brief', 'script', or 'spec'")
        if len(provided) > 1:
            raise ValueError(
                f"'brief', 'script', and 'spec' are mutually exclusive (got: {', '.join(provided)})"
            )
        if self.brief is not None and self.use_director:
            raise ValueError("'use_director' applies only to 'script' jobs; briefs always use the director")
        return self

    @model_validator(mode="after")
    def check_fps(self) -> CreateJobRequest:
        from engine.animation.scene_spec import SUPPORTED_FPS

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
