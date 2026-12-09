from __future__ import annotations

from fastapi import APIRouter

from api.app.core.config import get_settings
from api.app.dependencies.db import database_ready

router = APIRouter()


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get("/ready")
def ready() -> dict:
    settings = get_settings()
    db_ok = database_ready()
    return {
        "status": "ready" if db_ok else "degraded",
        "checks": {"database": db_ok},
        "version": settings.app_version,
    }
