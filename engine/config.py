from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore",
        env_prefix="VIKARA_",
    )

    app_name: str = "openmontage"
    app_version: str = "0.3.0"
    environment: str = Field(default="sandbox")
    log_level: str = Field(default="INFO")
    log_json: bool = Field(default=True)

    database_url: str = Field(
        default="sqlite:///./data/video_engine.db",
        description="SQLAlchemy database URL. PostgreSQL in deployment.",
    )
    data_dir: str = Field(default="./data")
    renders_dir: str = Field(default="./data/jobs")
    assets_dir: str = Field(default="./data/assets")
    assets_max_file_bytes: int = Field(default=52428800, ge=1024)

    imagegen_provider: str = Field(default="none")
    imagegen_model: str = Field(default="")
    imagegen_base_url: str = Field(default="")
    imagegen_api_key: str | None = Field(default=None)
    imagegen_timeout_seconds: float = Field(default=120.0, ge=1)

    narration_provider: str = Field(default="none")
    narration_model: str = Field(default="")
    narration_base_url: str = Field(default="")
    narration_api_key: str | None = Field(default=None)
    narration_voice: str = Field(default="alloy")
    narration_tone: str = Field(default="conversational")
    narration_speed: float = Field(default=1.0, ge=0.25, le=4.0)
    narration_timeout_seconds: float = Field(default=120.0, ge=1)
    music_volume: float = Field(default=0.35, ge=0.0, le=1.0)

    qa_duration_tolerance_seconds: float = Field(default=1.0, ge=0)
    qa_max_creative_revisions: int = Field(default=1, ge=0, le=5)
    qa_creative_review: bool = Field(default=False)
    qa_max_sample_frames: int = Field(default=24, ge=1, le=60)

    signing_secret: str = Field(default="")
    signed_url_ttl_seconds: int = Field(default=300, ge=10, le=86400)
    public_base_url: str = Field(default="")
    webhook_allowed_hosts: list[str] = Field(default_factory=list)
    webhook_max_attempts: int = Field(default=5, ge=1, le=20)
    webhook_timeout_seconds: float = Field(default=10.0, ge=1)
    webhook_poll_interval_seconds: float = Field(default=5.0, ge=0.5)
    webhook_allow_private_networks: bool = Field(default=False)

    api_key: str | None = Field(default=None)

    worker_poll_interval_seconds: float = Field(default=2.0, ge=0.1)
    worker_max_concurrent: int = Field(default=1, ge=1, le=64)
    worker_heartbeat_interval_seconds: float = Field(default=10.0, ge=1)
    worker_heartbeat_ttl_seconds: int = Field(default=60, ge=5)
    inline_worker: bool = Field(default=True)

    blender_path: str | None = Field(default=None)
    renderer_lib_path: str | None = Field(default=None)
    fontconfig_path: str | None = Field(default=None)
    render_timeout_seconds: int = Field(default=1800, ge=1)
    render_profile: str = Field(
        default="standard",
        description="Intermediate render profile: fast_preview, standard, or high. "
        "Delivery encoding is unaffected.",
    )
    render_bundle_cache: bool = Field(
        default=True,
        description="Bundle the Remotion project once and reuse it across scene renders.",
    )

    director_provider: str = Field(default="none")
    director_model: str = Field(default="")
    director_base_url: str = Field(default="")
    director_api_key: str | None = Field(default=None)
    director_timeout_seconds: float = Field(default=120.0, ge=1)
    director_max_output_tokens: int = Field(default=4096, ge=256)
    director_repair_attempts: int = Field(default=1, ge=0, le=3)

    @field_validator("api_key", mode="before")
    @classmethod
    def empty_api_key_is_unset(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("webhook_allowed_hosts")
    @classmethod
    def normalize_webhook_hosts(cls, hosts: list[str]) -> list[str]:
        return sorted({host.strip().rstrip(".").lower() for host in hosts if host.strip()})

    @model_validator(mode="after")
    def enforce_production_security(self):
        if self.environment.lower() in {"production", "prod"}:
            if not self.api_key or len(self.api_key) < 32:
                raise ValueError("Production requires VIKARA_API_KEY with at least 32 characters")
            if len(self.signing_secret) < 32:
                raise ValueError("Production requires VIKARA_SIGNING_SECRET with at least 32 characters")
            if self.webhook_allow_private_networks:
                raise ValueError("Production must not allow private callback destinations")
            if self.inline_worker:
                raise ValueError("Production must run a separate rendering worker")
            if not self.public_base_url.startswith("https://"):
                raise ValueError("Production requires an HTTPS VIKARA_PUBLIC_BASE_URL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
