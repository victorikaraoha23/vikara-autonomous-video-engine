from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
AssetKey = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_./-]{1,180}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Environment(StrEnum):
    CORRIDOR = "corridor"
    APARTMENT = "apartment"
    SUBWAY = "subway"
    SCHOOL = "school"
    HOSPITAL = "hospital"
    CABIN = "cabin"
    PLANE = "plane"
    OFFICE = "office"
    MOTEL = "motel"


class CharacterAction(StrEnum):
    IDLE = "idle"
    WALK = "walk"
    RUN = "run"
    POINT = "point"
    REACH = "reach"
    CROUCH = "crouch"
    FALL = "fall"


class CameraMove(StrEnum):
    STATIC = "static"
    PUSH_IN = "push_in"
    PULL_OUT = "pull_out"
    PAN_LEFT = "pan_left"
    PAN_RIGHT = "pan_right"


class Lighting(StrEnum):
    COLD_FLUORESCENT = "cold_fluorescent"
    WARM_PRACTICAL = "warm_practical"
    MOONLIGHT = "moonlight"
    EMERGENCY_RED = "emergency_red"
    NEUTRAL = "neutral"


class CharacterSpec(StrictModel):
    id: Identifier
    action: CharacterAction = CharacterAction.IDLE
    x: float = Field(default=0.5, ge=0, le=1)
    y: float = Field(default=0.78, ge=0.2, le=1)
    scale: float = Field(default=1.0, ge=0.5, le=1.8)
    facing: str = Field(default="right", pattern="^(left|right)$")
    is_lead: bool = True


class CaptionSpec(StrictModel):
    text: str = Field(min_length=1, max_length=180)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(ge=1)

    @model_validator(mode="after")
    def valid_range(self):
        if self.end_frame <= self.start_frame:
            raise ValueError("caption end_frame must be after start_frame")
        return self


class SceneSpec(StrictModel):
    id: Identifier
    duration_frames: int = Field(ge=45, le=90)
    environment: Environment
    camera: CameraMove = CameraMove.STATIC
    lighting: Lighting = Lighting.NEUTRAL
    characters: list[CharacterSpec] = Field(min_length=1, max_length=5)
    captions: list[CaptionSpec] = Field(default_factory=list, max_length=8)
    hud_location: str | None = Field(default=None, max_length=48)
    hud_time: str | None = Field(default=None, max_length=24)

    @model_validator(mode="after")
    def captions_fit_scene(self):
        if any(c.end_frame > self.duration_frames for c in self.captions):
            raise ValueError("caption timing exceeds scene duration")
        return self


class JobSpec(StrictModel):
    schema_version: str = Field(default="1.0", pattern=r"^1\.0$")
    job_id: Identifier
    title: str = Field(min_length=1, max_length=120)
    scenes: list[SceneSpec] = Field(min_length=1, max_length=30)
    narration_asset_key: AssetKey | None = None
    width: int = Field(default=1080, ge=1080, le=1080)
    height: int = Field(default=1920, ge=1920, le=1920)
    fps: int = Field(default=30, ge=30, le=30)

    @model_validator(mode="after")
    def validate_timeline(self):
        ids = [scene.id for scene in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("scene ids must be unique")
        if sum(s.duration_frames for s in self.scenes) > 2700:
            raise ValueError("maximum runtime is 90 seconds at 30 FPS")
        return self

    @property
    def total_frames(self) -> int:
        return sum(scene.duration_frames for scene in self.scenes)


class JobAccepted(StrictModel):
    job_id: str
    status: str
    status_url: str


class JobStatus(StrictModel):
    job_id: str
    status: str
    progress: float = Field(ge=0, le=1)
    created_at: str
    updated_at: str
    artifact_key: str | None = None
    error_code: str | None = None
    error_message: str | None = None
