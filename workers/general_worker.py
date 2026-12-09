"""Placeholder general production worker.

Phase 1 keeps rendering in-process behind the API for the existing prototype
render path. Phase 3 replaces this module with the Redis-backed worker that
drains the durable job queue, so Compose topology and volumes are already
shaped for that transition.
"""
from __future__ import annotations

import logging
import time

from engine.config import get_settings
from engine.database.session import create_all, get_engine, init_engine

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    init_engine(settings.database_url)
    create_all(get_engine())
    logger.info(
        "General worker started (idle placeholder until Phase 3)",
        extra={"extra": {"database_url_scheme": settings.database_url.split(":", 1)[0]}},
    )
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
