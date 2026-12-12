"""Scene families: validated 2D scene payloads rendered through the
motion-graphics component library.

Every family is a strict Pydantic model; arbitrary colors, code, or unknown
fields never reach the renderer. New families extend the Scene union in
scene_spec.py without changing existing families, so stored VideoSpecs keep
validating unchanged.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TRANSITION_NAMES = Literal[
    "cut", "directional_wipe", "mask_reveal", "scale_blend", "light_sweep"
]

SHOT_TYPES = Literal[
    "establishing", "wide", "medium", "close_up", "insert", "abstract"
]
CAMERA_MOVEMENTS = Literal[
    "static", "push_in", "pull_back", "pan_left", "pan_right",
    "tilt_up", "tilt_down", "drift",
]
LIGHTING_DIRECTIONS = Literal[
    "front", "side", "back_light", "top", "under", "ambient"
]
COLOR_TREATMENTS = Literal[
    "neutral", "warm_accent", "cold_accent", "high_contrast", "muted",
    "signature_accent",
]
FALLBACK_FAMILY_NAMES = Literal[
    "cinematic_hook", "kinetic_type", "concept_diagram", "process_flow",
    "comparison", "quote_insight", "atmospheric_metaphor", "infographic",
    "character_scene", "environment_scene", "documentary_vignette",
]


class ShotPlan(BaseModel):
    """Director's shot intent for one scene: what the shot shows and why.

    The visual concept (`intent`) is required; every other field defaults so
    the plan can be as specific as the story needs without blocking simple
    scenes. All values are constrained vocabulary — never raw styling.
    """

    shot_type: SHOT_TYPES = "medium"
    camera_movement: CAMERA_MOVEMENTS = "static"
    framing: str = Field(default="", max_length=200)
    subject: str = Field(default="", max_length=200)
    subject_action: str = Field(default="", max_length=200)
    environment: str = Field(default="", max_length=200)
    environment_action: str = Field(default="", max_length=200)
    background_action: str = Field(default="", max_length=200)
    lighting_direction: LIGHTING_DIRECTIONS = "ambient"
    color_treatment: COLOR_TREATMENTS = "neutral"
    intent: str = Field(min_length=3, max_length=300)


AUDIO_EVENT_NAMES = Literal["whoosh", "tick", "impact", "boing", "pop", "ding"]


class AudioEvent(BaseModel):
    """One director-declared sound accent inside a scene.

    `at` is a fraction of the scene duration (0 = scene start, 1 = scene
    end), so events stay aligned when durations change. Declared events
    replace the renderer's semantic defaults for that scene: the director is
    responsible for binding each accent to a real visual moment.
    """

    event: AUDIO_EVENT_NAMES
    at: float = Field(ge=0.0, le=1.0)


class SceneStoryMetadata(BaseModel):
    """Optional storytelling metadata shared by every scene type.

    All fields are optional and default to None so stored specs and direct
    VideoSpec submissions keep validating unchanged. `narration` binds the
    exact narration text this scene covers; `shot` carries the shot plan;
    `fallback_family` names the 2D family to use if a Blender scene cannot
    render; `audio_events` declares sound accents tied to visual moments.
    """

    narration: str | None = Field(default=None, max_length=2000)
    shot: ShotPlan | None = None
    fallback_family: FALLBACK_FAMILY_NAMES | None = None
    audio_events: list[AudioEvent] | None = Field(default=None, max_length=6)

    @field_validator("narration")
    @classmethod
    def narration_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("narration binding must not be blank")
        return value

    @model_validator(mode="after")
    def check_fallback(self) -> "SceneStoryMetadata":
        own_type = getattr(self, "type", None)
        if self.fallback_family is not None and own_type != "blender_3d":
            raise ValueError(
                "fallback_family applies only to blender_3d scenes; "
                "2D families always render"
            )
        return self


class SceneFamilyBase(SceneStoryMetadata):
    scene_id: str = Field(pattern=r"^scene_[0-9a-zA-Z_]{1,63}$")
    duration_seconds: float = Field(gt=0, le=60.0)
    transition_in: TRANSITION_NAMES = "cut"
    transition_out: TRANSITION_NAMES = "cut"


class CinematicHookScene(SceneFamilyBase):
    """Attention-grabbing opening: strong statement over an atmospheric motif."""

    type: Literal["cinematic_hook"] = "cinematic_hook"
    headline: str = Field(min_length=3, max_length=120)
    kicker: str | None = Field(default=None, max_length=120)
    motif: Literal["orbit", "particles", "light_rays"] = "particles"


class KineticTypeScene(SceneFamilyBase):
    """Emotionally or conceptually important phrase with kinetic emphasis."""

    type: Literal["kinetic_type"] = "kinetic_type"
    phrase: str = Field(min_length=2, max_length=160)
    emphasis: list[str] = Field(default_factory=list, max_length=5)
    motif: Literal["gradient", "waves", "orbit"] = "gradient"

    @model_validator(mode="after")
    def check_emphasis_words(self) -> KineticTypeScene:
        words = set(self.phrase.lower().replace(",", " ").split())
        for word in self.emphasis:
            if word.lower() not in words:
                raise ValueError(
                    f"emphasis word {word!r} does not appear in the phrase"
                )
        if len(self.emphasis) != len({w.lower() for w in self.emphasis}):
            raise ValueError("emphasis words must be unique")
        return self


class DiagramNodeSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{1,32}$")
    label: str = Field(min_length=1, max_length=60)
    role: Literal["primary", "secondary", "insight", "tension"] = "secondary"


class DiagramEdgeSpec(BaseModel):
    from_node: str = Field(pattern=r"^[a-z0-9_]{1,32}$")
    to_node: str = Field(pattern=r"^[a-z0-9_]{1,32}$")
    style: Literal["solid", "dashed", "tension"] = "solid"


class ConceptDiagramScene(SceneFamilyBase):
    """How concepts relate: validated nodes and animated connections."""

    type: Literal["concept_diagram"] = "concept_diagram"
    title: str | None = Field(default=None, max_length=120)
    nodes: list[DiagramNodeSpec] = Field(min_length=2, max_length=8)
    edges: list[DiagramEdgeSpec] = Field(min_length=1, max_length=10)
    layout: Literal["horizontal_flow", "radial", "layered"] = "horizontal_flow"

    @model_validator(mode="after")
    def check_graph(self) -> ConceptDiagramScene:
        ids = [node.id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("diagram node ids must be unique")
        id_set = set(ids)
        pairs = set()
        for edge in self.edges:
            if edge.from_node == edge.to_node:
                raise ValueError("diagram edges must connect distinct nodes")
            if edge.from_node not in id_set or edge.to_node not in id_set:
                raise ValueError(
                    f"edge {edge.from_node}->{edge.to_node} references unknown nodes"
                )
            pair = (edge.from_node, edge.to_node)
            if pair in pairs:
                raise ValueError(f"duplicate edge {edge.from_node}->{edge.to_node}")
            pairs.add(pair)
        reachable = {self.edges[0].from_node}
        changed = True
        while changed:
            changed = False
            for edge in self.edges:
                if edge.from_node in reachable and edge.to_node not in reachable:
                    reachable.add(edge.to_node)
                    changed = True
        if reachable != id_set:
            raise ValueError("every diagram node must be reachable from the first edge")
        return self


class ProcessFlowScene(SceneFamilyBase):
    """Sequences, cycles, causes and effects; loop=True draws a feedback loop."""

    type: Literal["process_flow"] = "process_flow"
    title: str | None = Field(default=None, max_length=120)
    steps: list[str] = Field(min_length=2, max_length=6)
    loop: bool = False

    @model_validator(mode="after")
    def check_steps(self) -> ProcessFlowScene:
        stripped = [step.strip() for step in self.steps]
        if any(not step for step in stripped):
            raise ValueError("process steps must not be blank")
        if len(stripped) != len(set(stripped)):
            raise ValueError("process steps must be unique")
        return self


class ComparisonPanelSpec(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    points: list[str] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def check_points(self) -> ComparisonPanelSpec:
        if any(not point.strip() for point in self.points):
            raise ValueError("comparison points must not be blank")
        if len(self.points) != len({p.strip() for p in self.points}):
            raise ValueError("comparison points must be unique")
        return self


class ComparisonScene(SceneFamilyBase):
    """Two conditions, behaviours, or outcomes side by side."""

    type: Literal["comparison"] = "comparison"
    title: str | None = Field(default=None, max_length=120)
    left: ComparisonPanelSpec
    right: ComparisonPanelSpec
    verdict: str | None = Field(default=None, max_length=140)


class QuoteInsightScene(SceneFamilyBase):
    """A discovery or conclusion, delivered as pull quote or insight panel."""

    type: Literal["quote_insight"] = "quote_insight"
    quote: str = Field(min_length=3, max_length=220)
    attribution: str | None = Field(default=None, max_length=80)
    kind: Literal["quote", "insight"] = "insight"


class AtmosphericMetaphorScene(SceneFamilyBase):
    """Abstract psychological experience communicated through visual symbolism."""

    type: Literal["atmospheric_metaphor"] = "atmospheric_metaphor"
    label: str = Field(min_length=2, max_length=120)
    motif: Literal[
        "waves", "orbit", "particles", "light_rays", "geometric", "network"
    ] = "waves"


class MetricSpec(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=12)
    detail: str | None = Field(default=None, max_length=90)


class CharacterActionCue(BaseModel):
    """A deterministic action change at a normalized point in the scene."""

    at: float = Field(ge=0.0, le=1.0)
    action: Literal[
        "idle", "walking", "running", "hesitating", "reaching", "turning",
        "pointing", "presenting", "thinking", "celebrating",
    ]
    pose: Literal["standing", "sitting", "hunched"] | None = None
    transition_seconds: float = Field(default=0.18, ge=0.0, le=0.75)


class CharacterPropInteraction(BaseModel):
    """One bounded phone pickup/hold/release interaction for a stickman."""

    prop: Literal["phone"] = "phone"
    hand: Literal["right"] = "right"
    grasp_at: float = Field(ge=0.0, le=1.0)
    release_at: float = Field(ge=0.0, le=1.0)
    transition_seconds: float = Field(default=0.24, ge=0.08, le=0.75)

    @model_validator(mode="after")
    def validate_timing(self) -> "CharacterPropInteraction":
        if self.release_at <= self.grasp_at:
            raise ValueError("release_at must be after grasp_at")
        if self.release_at - self.grasp_at < self.transition_seconds:
            raise ValueError("grasp and release transitions must not overlap")
        if self.release_at + self.transition_seconds > 1.0:
            raise ValueError("release transition must finish within the scene")
        return self


class CharacterSpec(BaseModel):
    """A reusable character instance; the same archetype is the same person."""

    archetype: Literal["figure", "shadow", "outline"] = "figure"
    style: Literal["flat_cartoon", "stickman"] = "flat_cartoon"
    stage_position: Literal["left", "center", "right"] = "center"
    pose: Literal["standing", "sitting", "hunched"] = "standing"
    action: Literal[
        "idle",
        "walking",
        "running",
        "hesitating",
        "reaching",
        "turning",
        "pointing",
        "presenting",
        "thinking",
        "celebrating",
    ] = "idle"
    accent_role: Literal[
        "accent_primary",
        "accent_secondary",
        "support_cyan",
        "semantic_tension",
        "semantic_insight",
    ] = "accent_primary"
    accented: bool = False
    action_track: list[CharacterActionCue] = Field(default_factory=list, max_length=12)
    prop_interaction: CharacterPropInteraction | None = None

    @field_validator("action_track")
    @classmethod
    def validate_action_track(cls, cues: list[CharacterActionCue]) -> list[CharacterActionCue]:
        positions = [cue.at for cue in cues]
        if positions != sorted(positions) or len(positions) != len(set(positions)):
            raise ValueError("action_track cue positions must be strictly increasing")
        return cues

    @model_validator(mode="after")
    def validate_prop_interaction(self) -> "CharacterSpec":
        if self.prop_interaction is not None and self.style != "stickman":
            raise ValueError("prop_interaction currently requires a stickman character")
        return self


class EnvironmentSpec(BaseModel):
    """A reusable psychological environment with a meaningful motion mode."""

    kind: Literal["room", "corridor", "maze", "abstract", "memory"] = "abstract"
    motion: Literal["static", "receding", "expanding", "looping"] = "static"
    intensity: float = Field(default=0.5, ge=0, le=1)


class CharacterScene(SceneFamilyBase):
    """A character living through the story moment inside an environment."""

    type: Literal["character_scene"] = "character_scene"
    label: str | None = Field(default=None, max_length=120)
    character: CharacterSpec = CharacterSpec()
    characters: list[CharacterSpec] | None = Field(default=None, max_length=3)
    speech_bubble: str | None = Field(default=None, max_length=80)
    system_line: bool = False
    joined_hands: bool = False
    accent_pulse: bool = False
    environment: EnvironmentSpec | None = None
    prop: Literal["none", "door", "clock", "mirror"] = "none"

    @model_validator(mode="after")
    def check_characters(self) -> CharacterScene:
        if self.characters:
            positions = [spec.stage_position for spec in self.characters]
            if len(positions) != len(set(positions)):
                raise ValueError("characters must have unique stage positions")
        cast = self.characters if self.characters else [self.character]
        accented = sum(1 for spec in cast if spec.accented)
        if accented > 1:
            raise ValueError("at most one accented figure per scene (one accent, one meaning)")
        if self.joined_hands and len(cast) < 2:
            raise ValueError("joined_hands needs at least two figures")
        if self.characters and (
            self.character.prop_interaction is not None
            or any(spec.prop_interaction is not None for spec in self.characters)
        ):
            raise ValueError("prop_interaction currently supports a single character scene only")
        if self.accent_pulse and not self.system_line:
            raise ValueError("accent_pulse requires system_line")
        if self.joined_hands and any(spec.style != "stickman" for spec in cast):
            raise ValueError("joined_hands requires every figure to be stickman")
        return self


class DocumentaryFigure(BaseModel):
    """One black-ink figure in a documentary vignette, placed by the renderer."""

    action: Literal[
        "idle",
        "walking",
        "running",
        "hesitating",
        "reaching",
        "turning",
        "pointing",
        "presenting",
        "thinking",
        "celebrating",
    ] = "idle"
    pose: Literal["standing", "sitting", "hunched"] = "standing"
    garment: Literal["hide", "none"] = "hide"


class DocumentaryVignetteScene(SceneFamilyBase):
    """One hand-drawn vignette of a long-form documentary: black-ink figures
    acting out a moment inside a flat-colour world, under an uppercase
    keyword label (HARSH WINTER, THE FIRST TOOLS)."""

    type: Literal["documentary_vignette"] = "documentary_vignette"
    label: str | None = Field(default=None, max_length=120)
    keyword_label: str = Field(min_length=2, max_length=36)
    environment: Literal["field", "forest", "camp", "cave", "winter", "river"] = "field"
    figures: list[DocumentaryFigure] = Field(min_length=1, max_length=5)
    props: list[Literal["fire", "tent", "basket", "rock", "tree", "spear"]] = Field(
        default_factory=list, max_length=4
    )

    @field_validator("keyword_label")
    @classmethod
    def check_keyword_label(cls, value: str) -> str:
        if value != value.upper():
            raise ValueError("keyword_label must be uppercase")
        return value


class EnvironmentScene(SceneFamilyBase):
    """The space itself carries the meaning: corridors, mazes, expanding rooms."""

    type: Literal["environment_scene"] = "environment_scene"
    label: str | None = Field(default=None, max_length=120)
    environment: EnvironmentSpec = EnvironmentSpec()


class InfographicScene(SceneFamilyBase):
    """Data, structured facts, and concise visual explanations."""

    type: Literal["infographic"] = "infographic"
    headline: str | None = Field(default=None, max_length=120)
    metrics: list[MetricSpec] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def check_metrics(self) -> InfographicScene:
        labels = [metric.label for metric in self.metrics]
        if len(labels) != len(set(labels)):
            raise ValueError("metric labels must be unique")
        return self


FAMILY_TYPES: dict[str, type[BaseModel]] = {
    family.model_fields["type"].default: type(family)
    for family in (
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
    )
}

REMOTION_FAMILY_TYPES = frozenset(FAMILY_TYPES)
