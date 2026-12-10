from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore",
        env_prefix="VIKARA_",
    )

    app_name: str = "vikara-video-engine"
    app_version: str = "0.2.0"
    environment: str = Field(default="sandbox")
    log_level: str = Field(default="INFO")
    log_json: bool = Field(default=True)

    database_url: str = Field(
        default="sqlite:///./data/video_engine.db",
        description="SQLAlchemy database URL. PostgreSQL in deployment.",
    )
    data_dir: str = Field(default="./data")
    renders_dir: str = Field(default="./data/jobs")
    assets_dir: str = Field(
        default="./data/assets",
        description="Persistent reusable asset library directory.",
    )
    assets_max_file_bytes: int = Field(
        default=52428800,
        ge=1024,
        description="Validation budget: reject assets larger than this.",
    )

    imagegen_provider: str = Field(
        default="none",
        description="Image-generation provider: 'none' or 'openai_compatible'.",
    )
    imagegen_model: str = Field(default="")
    imagegen_base_url: str = Field(default="")
    imagegen_api_key: str | None = Field(
        default=None,
        description="API key for the image provider. Never logged or returned.",
    )
    imagegen_timeout_seconds: float = Field(default=120.0, ge=1)

    narration_provider: str = Field(
        default="none",
        description="Narration (TTS) provider: 'none' or 'openai_compatible'.",
    )
    narration_model: str = Field(default="")
    narration_base_url: str = Field(default="")
    narration_api_key: str | None = Field(
        default=None,
        description="API key for the narration provider. Never logged or returned.",
    )
    narration_voice: str = Field(default="alloy")
    narration_speed: float = Field(default=1.0, ge=0.25, le=4.0)
    narration_timeout_seconds: float = Field(default=120.0, ge=1)
    music_volume: float = Field(default=0.35, ge=0.0, le=1.0)

    qa_duration_tolerance_seconds: float = Field(
        default=1.0,
        ge=0,
        description="Allowed |actual - planned| duration before technical QA fails.",
    )
    qa_max_creative_revisions: int = Field(
        default=1,
        ge=0,
        le=5,
        description="Bounded targeted-revision rounds when creative QA fails.",
    )
    qa_creative_review: bool = Field(
        default=False,
        description="Enable AI creative review (uses the director provider).",
    )
    qa_max_sample_frames: int = Field(default=12, ge=1, le=60)

    signing_secret: str = Field(
        default="",
        description="HMAC secret for signed download URLs and webhook signatures.",
    )
    signed_url_ttl_seconds: int = Field(default=300, ge=10, le=86400)

    webhook_max_attempts: int = Field(default=5, ge=1, le=20)
    webhook_timeout_seconds: float = Field(default=10.0, ge=1)
    webhook_poll_interval_seconds: float = Field(default=5.0, ge=0.5)
    webhook_allow_private_networks: bool = Field(
        default=True,
        description="Allow callbacks to private/loopback addresses (Compose deployments).",
    )

    api_key: str | None = Field(
        default=None,
        description="When set, mutating endpoints require X-API-Key.",
    )
    api_key_header: str = Field(default="X-API-Key")

    redis_url: str = Field(default="redis://localhost:6379/0")

    worker_poll_interval_seconds: float = Field(default=2.0, ge=0.1)
    worker_max_concurrent: int = Field(default=1, ge=1, le=64)
    worker_heartbeat_interval_seconds: float = Field(default=10.0, ge=1)
    worker_heartbeat_ttl_seconds: int = Field(default=60, ge=5)
    inline_worker: bool = Field(
        default=True,
        description="Dev mode: API process also runs an inline worker thread. "
        "Disable in deployment where the worker service owns rendering.",
    )

    blender_path: str | None = Field(
        default=None,
        description="Path to a headless Blender binary; defaults to PATH lookup.",
    )
    renderer_lib_path: str | None = Field(
        default=None,
        description="Optional directory added to LD_LIBRARY_PATH for Blender/Chromium subprocesses.",
    )
    fontconfig_path: str | None = Field(
        default=None,
        description="Optional FONTCONFIG_PATH for headless Chromium on hosts without system fonts.",
    )

    render_timeout_seconds: int = Field(default=1800, ge=1)

    director_provider: str = Field(
        default="none",
        description="AI provider for the director: 'none', 'openai_compatible', or 'anthropic'.",
    )
    director_model: str = Field(
        default="",
        description="Model name the director requests from the provider.",
    )
    director_base_url: str = Field(
        default="",
        description="Override the provider API base URL (OpenAI-compatible providers).",
    )
    director_api_key: str | None = Field(
        default=None,
        description="API key for the director provider. Never logged or returned.",
    )
    director_timeout_seconds: float = Field(default=120.0, ge=1)
    director_max_output_tokens: int = Field(default=4096, ge=256)
    director_repair_attempts: int = Field(
        default=1,
        ge=0,
        le=3,
        description="How many times the director re-prompts the model with validation errors.",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
