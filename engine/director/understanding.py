"""Content understanding and narrative structure: the director's creative reasoning.

These models capture *why* the storyboard is shaped the way it is: what the
content is about, how the story unfolds, and what each narrative beat must
achieve. They are validated outputs of the director, stored with the plan,
and consumed by prompts, QA, and future revision logic.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator

NARRATIVE_BEAT_ROLES: frozenset[str] = frozenset(
    {
        "hook",
        "curiosity",
        "context",
        "conflict",
        "escalation",
        "revelation",
        "explanation",
        "reflection",
        "resolution",
        "cta",
    }
)

LEGACY_BEAT_ROLES: frozenset[str] = frozenset({"development", "key_insight"})


class ContentUnderstanding(BaseModel):
    """Structured comprehension of the brief or script."""

    subject: str = Field(min_length=3, max_length=200)
    thesis: str = Field(min_length=3, max_length=500)
    audience: str = Field(default="", max_length=500)
    takeaways: list[str] = Field(min_length=1, max_length=5)
    emotional_arc: list[str] = Field(min_length=2, max_length=8)
    claims_to_verify: list[str] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def check_lists(self) -> ContentUnderstanding:
        if any(not item.strip() for item in self.takeaways):
            raise ValueError("takeaways must not be blank")
        if len(self.takeaways) != len({t.strip() for t in self.takeaways}):
            raise ValueError("takeaways must be unique")
        if any(not item.strip() for item in self.emotional_arc):
            raise ValueError("emotional_arc beats must not be blank")
        return self


class NarrativeStructure(BaseModel):
    """The story skeleton every video follows (beats may be brief but must exist)."""

    hook: str = Field(min_length=3, max_length=300)
    context: str = Field(min_length=3, max_length=500)
    development: list[str] = Field(default_factory=list, max_length=6)
    key_insight: str = Field(min_length=3, max_length=300)
    resolution: str = Field(min_length=3, max_length=300)
    cta: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def check_development(self) -> NarrativeStructure:
        if any(not item.strip() for item in self.development):
            raise ValueError("development beats must not be blank")
        return self


class NarrativeBeat(BaseModel):
    """Maps one narrative role onto one or more scene ids."""

    role: str
    scene_ids: list[str] = Field(min_length=1, max_length=8)
    purpose: str = Field(min_length=3, max_length=300)

    @field_validator("role")
    @classmethod
    def check_role(cls, value: str) -> str:
        allowed = NARRATIVE_BEAT_ROLES | LEGACY_BEAT_ROLES
        if value not in allowed:
            raise ValueError(
                f"beat role must be one of {sorted(NARRATIVE_BEAT_ROLES)}; got {value!r}"
            )
        return value
