"""Alembic environment.

Pulls the database URL from :class:`equity_research.config.Settings` so the
project has a single source of truth, but allows override via
``-x url=postgresql+psycopg://...`` for one-off operations against another DB.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from equity_research.config import get_settings
from equity_research.data.storage.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Resolve URL with the following precedence:
#   1. ``sqlalchemy.url`` already set on the Config object (e.g. by a test
#      fixture calling ``cfg.set_main_option("sqlalchemy.url", ...)``)
#   2. CLI override: ``alembic -x url=postgresql+psycopg://...``
#   3. ``Settings.database_url`` (i.e. ``DATABASE_URL`` env / .env / default)
# The previously-set check is essential — without it, programmatic callers
# can't redirect alembic to a different database.
if not config.get_main_option("sqlalchemy.url"):
    _x_args = context.get_x_argument(as_dictionary=True)
    config.set_main_option(
        "sqlalchemy.url", _x_args.get("url") or get_settings().database_url
    )

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to stdout (no DB connection); used for ``alembic upgrade --sql``."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
