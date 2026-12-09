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

    api_key: str | None = Field(
        default=None,
        description="When set, mutating endpoints require X-API-Key.",
    )
    api_key_header: str = Field(default="X-API-Key")

    redis_url: str = Field(default="redis://localhost:6379/0")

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
