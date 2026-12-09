from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from engine.database.models import Base

_ENGINE: Engine | None = None
_SESSION_FACTORY: sessionmaker | None = None


def create_db_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        return create_engine(database_url, connect_args={"check_same_thread": False})
    return create_engine(database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)


def init_engine(database_url: str) -> Engine:
    global _ENGINE, _SESSION_FACTORY
    _ENGINE = create_db_engine(database_url)
    _SESSION_FACTORY = sessionmaker(bind=_ENGINE, expire_on_commit=False)
    return _ENGINE


def get_engine() -> Engine:
    if _ENGINE is None:
        raise RuntimeError("Database engine not initialised; call init_engine first")
    return _ENGINE


def create_all(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def check_connection(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@contextmanager
def session_scope() -> Session:
    if _SESSION_FACTORY is None:
        raise RuntimeError("Database engine not initialised; call init_engine first")
    session = _SESSION_FACTORY()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
