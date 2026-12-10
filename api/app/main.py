from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header

from api.app.core.config import get_settings
from api.app.core.logging import configure_logging
from api.app.dependencies.auth import require_api_key, verify_download_access
from api.app.dependencies.db import ensure_database, get_job_repository
from api.app.routes import assets, health, jobs
from engine.database.repositories import JobRepository, WebhookDeliveryRepository
from engine.database.session import create_all, get_engine
from engine.delivery.webhooks import WebhookDispatcher


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    ensure_database()
    create_all(get_engine())
    dispatcher = WebhookDispatcher(
        WebhookDeliveryRepository(),
        secret=settings.signing_secret,
        timeout_seconds=settings.webhook_timeout_seconds,
        max_attempts=settings.webhook_max_attempts,
        poll_interval_seconds=settings.webhook_poll_interval_seconds,
    )
    dispatcher_thread = threading.Thread(
        target=dispatcher.run, name="webhook-dispatcher", daemon=True
    )
    dispatcher_thread.start()
    try:
        yield
    finally:
        dispatcher.stop()
        dispatcher_thread.join(timeout=5)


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
    return jobs.create_job(payload, repo, require_api_key())


@app.get("/jobs/{job_id}", include_in_schema=False)
def legacy_get_job(job_id: str, repo: JobRepository = Depends(get_job_repository)):
    return jobs.get_job(job_id, repo, require_api_key())


@app.get("/jobs/{job_id}/video", include_in_schema=False)
def legacy_get_video(
    job_id: str,
    token: str | None = None,
    x_api_key: str | None = Header(default=None),
    repo: JobRepository = Depends(get_job_repository),
):
    return jobs.get_video(job_id, repo, verify_download_access(job_id, token, x_api_key))
