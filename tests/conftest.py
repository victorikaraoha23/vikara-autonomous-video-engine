from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

_TMP = tempfile.mkdtemp(prefix="vikara-test-")
os.environ.setdefault("VIKARA_DATABASE_URL", f"sqlite:///{_TMP}/test.db")
os.environ.setdefault("VIKARA_RENDERS_DIR", f"{_TMP}/jobs")
os.environ.setdefault("VIKARA_DATA_DIR", _TMP)
os.environ.setdefault("VIKARA_ASSETS_DIR", f"{_TMP}/assets")
os.environ.setdefault("VIKARA_LOG_JSON", "false")

from fastapi.testclient import TestClient  # noqa: E402

from api.app.dependencies.db import ensure_database  # noqa: E402
from api.app.main import app  # noqa: E402
from engine.database.models import Base  # noqa: E402
from engine.database.session import create_all, get_engine, init_engine  # noqa: E402


def make_client() -> TestClient:
    ensure_database()
    create_all(get_engine())
    return TestClient(app)


def reset_database() -> None:
    engine = init_engine(os.environ["VIKARA_DATABASE_URL"])
    Base.metadata.drop_all(engine)
    create_all(engine)
