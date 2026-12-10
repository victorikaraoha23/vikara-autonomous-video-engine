from __future__ import annotations

from fastapi import APIRouter, Depends

from api.app.dependencies.auth import require_api_key
from engine.observability.metrics import METRICS

router = APIRouter()


@router.get("/metrics")
def metrics(auth: None = Depends(require_api_key)) -> dict:
    """In-process pipeline metrics: stage durations, LLM calls, renders, QA outcomes."""
    return METRICS.snapshot()
