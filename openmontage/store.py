from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class JobStore:
    """Atomic local job state for development; production uses the Modal job adapter."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()

    def _path(self, job_id: str) -> Path:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", job_id):
            raise ValueError("invalid job id")
        return self.root / f"{job_id}.json"

    def create(self, job_id: str, spec: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        record = {"job_id": job_id, "status": "queued", "progress": 0.0,
                  "created_at": now, "updated_at": now, "spec": spec,
                  "artifact_key": None, "error_code": None, "error_message": None}
        with self._lock:
            path = self._path(job_id)
            if path.exists():
                raise FileExistsError(job_id)
            self._write(path, record)
        return record

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            path = self._path(job_id)
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def update(self, job_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            path = self._path(job_id)
            record = json.loads(path.read_text(encoding="utf-8"))
            record.update(changes, updated_at=utc_now())
            self._write(path, record)
            return record

    @staticmethod
    def _write(path: Path, record: dict[str, Any]) -> None:
        fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
