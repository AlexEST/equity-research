"""Structured logging setup.

Default format is JSON for machine-readability (so logs from ingestion / backtest
runs can be grepped and parsed). The ``console`` renderer is intended for local
debugging only.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, cast

import structlog
from structlog.types import FilteringBoundLogger

from .config import Settings, get_settings


def configure_logging(settings: Settings | None = None) -> None:
    """Configure stdlib ``logging`` and ``structlog`` consistently.

    Idempotent: safe to call multiple times. The stdlib root logger is set up
    so that libraries using plain ``logging.getLogger(...)`` produce output in
    the same format as structlog loggers.
    """
    settings = settings or get_settings()
    level = getattr(logging, settings.log_level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    renderer: Any = (
        structlog.processors.JSONRenderer()
        if settings.log_format == "json"
        else structlog.dev.ConsoleRenderer(colors=True)
    )

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        # Use the stdlib factory so emitted records have ``.name`` (required
        # by ``structlog.stdlib.add_logger_name``) and so output routes
        # through the root handler configured above. ``PrintLoggerFactory``
        # would short-circuit stdlib and break those processors.
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> FilteringBoundLogger:
    """Return a bound structlog logger; lazily configures on first call.

    Concrete type is ``FilteringBoundLogger`` because ``configure_logging``
    sets ``wrapper_class=structlog.make_filtering_bound_logger(...)``.
    """
    if not structlog.is_configured():
        configure_logging()
    return cast(FilteringBoundLogger, structlog.get_logger(name))
