"""General production worker entrypoint.

Claims queued jobs from the database, heartbeats while rendering, reuses
scene checkpoints on retry, and recovers stale jobs. Run one worker to
start; scale cautiously since Blender and Chromium are resource-hungry.
"""
from __future__ import annotations

import signal

from api.app.core.logging import configure_logging
from engine.config import get_settings
from engine.database.session import create_all, get_engine, init_engine
from engine.orchestration.worker import Worker


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    init_engine(settings.database_url)
    create_all(get_engine())

    worker = Worker()
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    signal.signal(signal.SIGINT, lambda *_: worker.stop())
    worker.run()


if __name__ == "__main__":
    main()
