"""SQLAlchemy engine and session factories.

The engine is process-cached via :func:`get_engine`; tests construct their
own engine pointing at a dedicated test database (see
``tests/data/storage/conftest.py``) and bypass the cache.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from equity_research.config import Settings, get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return a process-wide cached :class:`Engine` bound to ``DATABASE_URL``."""
    settings: Settings = get_settings()
    return create_engine(
        settings.database_url,
        future=True,
        pool_pre_ping=True,
        echo=False,
    )


def make_engine(url: str) -> Engine:
    """Construct a fresh engine for an explicit URL (used by tests)."""
    return create_engine(url, future=True, pool_pre_ping=True, echo=False)


def get_sessionmaker(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False)


@contextmanager
def session_scope(engine: Engine | None = None) -> Iterator[Session]:
    """Context-managed session: commits on success, rolls back on exception."""
    session = get_sessionmaker(engine)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
