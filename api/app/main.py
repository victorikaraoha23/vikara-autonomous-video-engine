from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from api.app.core.config import get_settings
from api.app.core.logging import configure_logging
from api.app.dependencies.db import ensure_database, get_job_repository
from api.app.routes import assets, health, jobs
from engine.database.repositories import JobRepository
from engine.database.session import create_all, get_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    ensure_database()
    create_all(get_engine())
    yield


app = FastAPI(
    title="Vikara Autonomous Video Engine",
    version=get_settings().app_version,
    lifespan=lifespan,
)

app.include_router(health.router, prefix="/v1", tags=["health"])
app.include_router(jobs.router, prefix="/v1", tags=["jobs"])
app.include_router(assets.router, prefix="/v1", tags=["assets"])


@app.get("/health", include_in_schema=False)
def legacy_health():
    return health.health()


@app.post("/jobs", status_code=202, include_in_schema=False)
def legacy_create_job(
    payload: jobs.CreateJobRequest,
    repo: JobRepository = Depends(get_job_repository),
):
    return jobs.create_job(payload, repo)


@app.get("/jobs/{job_id}", include_in_schema=False)
def legacy_get_job(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    return jobs.get_job(job_id, repo)


@app.get("/jobs/{job_id}/video", include_in_schema=False)
def legacy_get_video(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    return jobs.get_video(job_id, repo)
