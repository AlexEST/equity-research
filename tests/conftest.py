"""Shared pytest fixtures.

DB scaffolding is defined here at the top level so any test tree
(``tests/data/``, ``tests/universe/``, future ones) gets the same
session-scoped ``db_engine`` and per-test ``db_session`` without
duplicating setup or running into the "two engines, one DB" race
that re-exporting from a sub-tree conftest produces.

Strategy:

* Once per session, drop and recreate a dedicated
  ``equity_research_test`` database, then run Alembic migrations
  against it. This is the only place the schema is exercised end-to-
  end, which catches drift between models and migrations.
* Per test, open a Connection, begin a transaction, bind a Session to
  that connection, and roll back at the end. Tests can ``flush``
  freely without contaminating each other.

If Postgres isn't reachable, the session-scoped fixture skips, which
in turn skips every test that asks for ``db_session``.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from equity_research.config import get_settings
from equity_research.data.storage.session import make_engine

TEST_DB_NAME = "equity_research_test"

# Resolve the project root (where alembic.ini lives) once. parents[1] is
# ``equity-research/`` from ``tests/conftest.py``.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _swap_database(url: str, db_name: str) -> str:
    """Return ``url`` with its database name replaced by ``db_name``."""
    base, _ = url.rsplit("/", 1)
    return f"{base}/{db_name}"


@pytest.fixture(autouse=True)
def _isolate_settings_cache() -> Iterator[None]:
    """Reset the cached :func:`get_settings` between tests so env-var
    ``monkeypatch`` calls in one test never leak into another."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def _admin_engine() -> Iterator[Engine]:
    """Engine bound to the ``postgres`` database for create/drop ops.

    A short ``connect_timeout`` is appended so the skip path on a
    missing Postgres returns in seconds rather than the OS default
    (~20s per retry).
    """
    base_url = get_settings().database_url
    admin_url = _swap_database(base_url, "postgres")
    sep = "&" if "?" in admin_url else "?"
    admin_url_with_timeout = f"{admin_url}{sep}connect_timeout=3"
    engine = make_engine(admin_url_with_timeout).execution_options(isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"PostgreSQL not reachable at {admin_url!s}: {exc}")
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def db_engine(_admin_engine: Engine) -> Iterator[Engine]:
    """Test-DB engine with schema migrated to head, scoped to the session."""
    test_url = _swap_database(get_settings().database_url, TEST_DB_NAME)

    with _admin_engine.connect() as conn:
        conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
        conn.execute(sa.text(f'CREATE DATABASE "{TEST_DB_NAME}"'))

    cfg = Config(str(_PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_PROJECT_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", test_url)
    command.upgrade(cfg, "head")

    engine = make_engine(test_url)
    yield engine
    engine.dispose()

    with _admin_engine.connect() as conn:
        conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    """Per-test transactional session. Rolled back at teardown for isolation.

    Uses ``join_transaction_mode="create_savepoint"`` so the session's own
    transaction lifecycle stays nested inside the outer ``connection.begin()``
    block — closing the session ends the savepoint, not the outer
    transaction, which we own and roll back ourselves.
    """
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()
