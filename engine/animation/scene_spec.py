from __future__ import annotations

from typing import Literal, Union

from pydantic import BaseModel, Field, field_validator, model_validator

from engine.animation.families import (
    AtmosphericMetaphorScene,
    CinematicHookScene,
    ComparisonScene,
    ConceptDiagramScene,
    InfographicScene,
    KineticTypeScene,
    ProcessFlowScene,
    CharacterScene,
    EnvironmentScene,
    DocumentaryVignetteScene,
    QuoteInsightScene,
    SceneStoryMetadata,
)

SUPPORTED_FPS = {24, 25, 30, 60}
MAX_SCENES = 60
MAX_SCENE_DURATION_SECONDS = 60.0
MAX_TOTAL_DURATION_SECONDS = 600.0
MIN_DIMENSION = 64
MAX_DIMENSION = 4096

BLENDER_COLOR_ROLES = Literal[
    "accent_primary",
    "accent_secondary",
    "accent_tertiary",
    "support_cyan",
    "support_blue",
    "semantic_insight",
    "semantic_tension",
    "text_primary",
]
BLENDER_BACKGROUND_ROLES = Literal[
    "background_base",
    "background_charcoal",
    "background_ink",
    "surface_purple",
]


class TypographyScene(SceneStoryMetadata):
    """2D animated text scene rendered with Remotion."""

    type: Literal["remotion_typography"] = "remotion_typography"
    scene_id: str = Field(pattern=r"^scene_[0-9a-zA-Z_]{1,63}$")
    duration_seconds: float = Field(gt=0, le=MAX_SCENE_DURATION_SECONDS)
    title: str = Field(min_length=1, max_length=300)
    subtitle: str | None = Field(default=None, max_length=300)
    background: Literal["dark", "light", "gradient"] = "gradient"
    animation: Literal["fade_up", "typewriter", "zoom"] = "fade_up"


class BlenderObject(BaseModel):
    """A Blender object may select only a semantic role from the active brand."""

    asset_id: str = Field(pattern=r"^[0-9a-zA-Z_]{1,63}$")
    geometry: Literal["torus_knot", "icosphere", "cube", "cylinder"] = "icosphere"
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: float = Field(default=1.0, gt=0, le=100)
    color_role: BLENDER_COLOR_ROLES = "accent_primary"
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$", deprecated=True)
    spin: Literal["none", "clockwise", "counter_clockwise"] = "clockwise"


class CameraMotion(BaseModel):
    movement: Literal["static", "dolly_in", "orbit"] = "dolly_in"
    start_distance: float = Field(default=8.0, gt=0, le=100)
    end_distance: float = Field(default=5.0, gt=0, le=100)

    @model_validator(mode="after")
    def check_distances(self) -> CameraMotion:
        if self.movement == "dolly_in" and self.end_distance >= self.start_distance:
            raise ValueError("dolly_in requires end_distance < start_distance")
        if self.movement == "orbit" and self.start_distance != self.end_distance:
            raise ValueError("orbit requires equal start and end distances")
        return self


class LightingPreset(BaseModel):
    preset: Literal["studio_soft", "cinematic_dark", "bright_ambient"] = "studio_soft"
    key_light_energy: float = Field(default=1000.0, gt=0, le=100000)


class BlenderRenderSettings(BaseModel):
    engine: Literal["CYCLES", "BLENDER_WORKBENCH"] = "CYCLES"
    samples: int = Field(default=32, ge=1, le=4096)


FALLBACK_SCENE_TYPES = Union[
    CinematicHookScene,
    KineticTypeScene,
    ConceptDiagramScene,
    ProcessFlowScene,
    ComparisonScene,
    QuoteInsightScene,
    AtmosphericMetaphorScene,
    InfographicScene,
    CharacterScene,
    DocumentaryVignetteScene,
    EnvironmentScene,
]


class BlenderScene(SceneStoryMetadata):
    """3D scene built from trusted templates and the active brand palette."""

    type: Literal["blender_3d"] = "blender_3d"
    scene_id: str = Field(pattern=r"^scene_[0-9a-zA-Z_]{1,63}$")
    duration_seconds: float = Field(gt=0, le=MAX_SCENE_DURATION_SECONDS)
    template: Literal["abstract_object_animation", "thought_loop", "neural_network", "maze", "time_perception"] = "abstract_object_animation"
    visual_goal: str = Field(min_length=3, max_length=500)
    background_role: BLENDER_BACKGROUND_ROLES = "background_base"
    background_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$", deprecated=True)
    objects: list[BlenderObject] = Field(min_length=1, max_length=10)
    camera: CameraMotion = CameraMotion()
    lighting: LightingPreset = LightingPreset()
    render: BlenderRenderSettings = BlenderRenderSettings()
    fallback_scene: FALLBACK_SCENE_TYPES | None = None

    @model_validator(mode="after")
    def check_fallback_scene(self) -> "BlenderScene":
        if self.fallback_scene is not None:
            fallback_type = self.fallback_scene.type
            if self.fallback_family is None:
                self.fallback_family = fallback_type
            elif self.fallback_family != fallback_type:
                raise ValueError(
                    "fallback_family must match fallback_scene.type: "
                    f"{self.fallback_family} != {fallback_type}"
                )
        return self


Scene = Union[
    TypographyScene,
    BlenderScene,
    CinematicHookScene,
    KineticTypeScene,
    ConceptDiagramScene,
    ProcessFlowScene,
    ComparisonScene,
    QuoteInsightScene,
    AtmosphericMetaphorScene,
    InfographicScene,
    CharacterScene,
    EnvironmentScene,
    DocumentaryVignetteScene,
]


class VideoSpec(BaseModel):
    """A complete, deterministic production plan: scene list plus delivery settings.

    Version 1 remains the compatibility contract. Additive optional/defaulted
    fields may be introduced without a version bump. Any incompatible schema
    change must add an explicit migration before the new version is accepted.
    """

    spec_version: Literal["1"] = "1"
    title: str = Field(default="A short story", max_length=200)
    width: int = Field(gt=0, le=4096)
    height: int = Field(gt=0, le=4096)
    fps: int
    scenes: list[Scene] = Field(min_length=1, max_length=MAX_SCENES)

    @field_validator("fps")
    @classmethod
    def fps_supported(cls, value: int) -> int:
        if value not in SUPPORTED_FPS:
            raise ValueError(f"fps must be one of {sorted(SUPPORTED_FPS)}")
        return value

    @model_validator(mode="after")
    def check_scene_ids_unique(self) -> VideoSpec:
        ids = [scene.scene_id for scene in self.scenes]
        duplicates = {scene_id for scene_id in ids if ids.count(scene_id) > 1}
        if duplicates:
            raise ValueError(f"scene_id values must be unique; duplicated: {sorted(duplicates)}")
        return self

    @model_validator(mode="after")
    def check_total_duration(self) -> VideoSpec:
        total = sum(scene.duration_seconds for scene in self.scenes)
        if total > MAX_TOTAL_DURATION_SECONDS:
            raise ValueError(
                f"total scene duration {total:.1f}s exceeds the {MAX_TOTAL_DURATION_SECONDS:.0f}s maximum"
            )
        return self

    @model_validator(mode="after")
    def check_resolution(self) -> VideoSpec:
        for name, value in (("width", self.width), ("height", self.height)):
            if value % 2 != 0:
                raise ValueError(f"{name} must be an even number for H.264 encoding")
            if not MIN_DIMENSION <= value <= MAX_DIMENSION:
                raise ValueError(
                    f"{name} must be between {MIN_DIMENSION} and {MAX_DIMENSION}"
                )
        return self
