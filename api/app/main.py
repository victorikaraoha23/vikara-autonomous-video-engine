from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header

from api.app.core.config import get_settings
from api.app.core.logging import configure_logging
from api.app.dependencies.auth import require_api_key, verify_download_access
from api.app.dependencies.db import ensure_database, get_job_repository
from api.app.routes import assets, capabilities, health, jobs, metrics, specifications
from engine.database.repositories import JobRepository


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    ensure_database()

    worker = None
    worker_thread = None
    if settings.inline_worker:
        from engine.orchestration.worker import Worker

        worker = Worker()
        worker_thread = threading.Thread(
            target=worker.run, name="inline-video-worker", daemon=True
        )
        worker_thread.start()
    try:
        yield
    finally:
        if worker is not None:
            worker.stop()
        if worker_thread is not None:
            worker_thread.join(timeout=30)


app = FastAPI(
    title="OpenMontage Autonomous Video Engine",
    version=get_settings().app_version,
    lifespan=lifespan,
)

app.include_router(health.router, prefix="/v1", tags=["health"])
app.include_router(capabilities.router, prefix="/v1", tags=["capabilities"])
app.include_router(specifications.router, prefix="/v1", tags=["specifications"])
app.include_router(jobs.router, prefix="/v1", tags=["jobs"])
app.include_router(assets.router, prefix="/v1", tags=["assets"])
app.include_router(metrics.router, prefix="/v1", tags=["health"])


@app.get("/health", include_in_schema=False)
def legacy_health():
    return health.health()


@app.post("/jobs", status_code=202, include_in_schema=False)
def legacy_create_job(
    payload: jobs.CreateJobRequest,
    repo: JobRepository = Depends(get_job_repository),
    auth: None = Depends(require_api_key),
):
    return jobs.create_job(payload, repo, auth)


@app.get("/jobs/{job_id}", include_in_schema=False)
def legacy_get_job(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
    auth: None = Depends(require_api_key),
):
    return jobs.get_job(job_id, repo, auth)


@app.get("/jobs/{job_id}/video", include_in_schema=False)
def legacy_get_video(
    job_id: str,
    token: str | None = None,
    x_api_key: str | None = Header(default=None),
    repo: JobRepository = Depends(get_job_repository),
):
    return jobs.get_video(job_id, repo, verify_download_access(job_id, token, x_api_key))
