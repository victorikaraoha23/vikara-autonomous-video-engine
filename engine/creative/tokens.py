"""Brand token models: the machine-readable contract between brand config and renderers.

Every renderer (Remotion, Blender, audio) consumes a serialized BrandTokens
document; no renderer may hard-code brand colors, fonts, sizes, or timing.
Palette values are restricted to brand-defined semantic roles — arbitrary hex
values from specs or models never reach a renderer.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

HEX_PATTERN = r"^#[0-9a-fA-F]{6}$"


class ColorToken(BaseModel):
    """One named color with a documented role."""

    hex: str = Field(pattern=HEX_PATTERN)
    role: str = Field(min_length=3, max_length=200)


class Palette(BaseModel):
    """Semantic color roles. Scenes reference role names, never raw hex."""

    background_base: ColorToken
    background_charcoal: ColorToken
    background_ink: ColorToken
    surface_purple: ColorToken
    text_primary: ColorToken
    text_secondary: ColorToken
    text_on_light: ColorToken
    accent_primary: ColorToken
    accent_secondary: ColorToken
    accent_tertiary: ColorToken
    support_cyan: ColorToken
    support_blue: ColorToken
    semantic_insight: ColorToken
    semantic_tension: ColorToken
    surface_light: ColorToken
    glow_weak: str = Field(pattern=r"^#[0-9a-fA-F]{8}$")
    glow_strong: str = Field(pattern=r"^#[0-9a-fA-F]{8}$")

    def hex_of(self, role: str) -> str:
        token = getattr(self, role, None)
        if not isinstance(token, ColorToken):
            raise KeyError(f"Unknown palette role: {role}")
        return token.hex


class FontFace(BaseModel):
    family: str = Field(min_length=1, max_length=64)
    source: str = Field(min_length=1, max_length=200)
    weight_range: tuple[int, int] = Field(default=(100, 900))


class TypographyTokens(BaseModel):
    """Bundled, locally available fonts plus the type scale for 1080x1920."""

    display: FontFace
    text: FontFace
    scale: dict[str, int] = Field(default_factory=dict)
    weights: dict[str, int] = Field(default_factory=dict)
    line_heights: dict[str, float] = Field(default_factory=dict)
    tracking_display_em: float = Field(default=-0.02, ge=-0.1, le=0.2)
    max_title_lines: int = Field(default=4, ge=1, le=8)

    def font_stack(self, face: FontFace) -> str:
        return f'"{face.family}", "Arial", sans-serif'


class SafeArea(BaseModel):
    """Per-side insets keeping content clear of platform UI and captions."""

    top: int = Field(ge=0)
    bottom: int = Field(ge=0)
    left: int = Field(ge=0)
    right: int = Field(ge=0)
    caption_band_bottom: int = Field(ge=0)
    progress_bar_bottom: int = Field(ge=0)

    def content_height(self, height: int) -> int:
        return height - self.top - self.bottom


class CompositionTokens(BaseModel):
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: int = Field(gt=0)
    safe_area: SafeArea
    max_text_width: int = Field(gt=0)


class MotionTokens(BaseModel):
    entrance_seconds: float = Field(gt=0, le=3)
    exit_seconds: float = Field(gt=0, le=3)
    stagger_seconds: float = Field(gt=0, le=1)
    easing: dict[str, list[float]] = Field(default_factory=dict)


class TransitionToken(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    duration_seconds: float = Field(gt=0, le=3)
    description: str = Field(min_length=3, max_length=300)


class TransitionTokens(BaseModel):
    supported: list[TransitionToken] = Field(min_length=1)

    def duration_of(self, name: str) -> float:
        for transition in self.supported:
            if transition.name == name:
                return transition.duration_seconds
        raise KeyError(f"Unknown transition: {name}")


class SoundEvent(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    family: str = Field(min_length=3, max_length=64)
    description: str = Field(min_length=3, max_length=300)


class SoundTokens(BaseModel):
    music_volume: float = Field(ge=0.0, le=1.0)
    events: list[SoundEvent] = Field(min_length=1)

    def event(self, name: str) -> SoundEvent:
        for item in self.events:
            if item.name == name:
                return item
        raise KeyError(f"Unknown sound event: {name}")


class BrandTokens(BaseModel):
    """Complete, versioned brand identity consumed by all renderers."""

    brand: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    version: str = Field(pattern=r"^[0-9a-zA-Z_.-]{1,32}$")
    palette: Palette
    typography: TypographyTokens
    composition: CompositionTokens
    motion: MotionTokens
    transitions: TransitionTokens
    sound: SoundTokens
