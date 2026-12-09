from __future__ import annotations

from api.app.core.config import get_settings
from engine.database.repositories import JobRepository
from engine.database.session import check_connection, get_engine, init_engine


def ensure_database() -> None:
    settings = get_settings()
    init_engine(settings.database_url)


def get_job_repository() -> JobRepository:
    return JobRepository()


def database_ready() -> bool:
    try:
        return check_connection(get_engine())
    except Exception:
        return False
