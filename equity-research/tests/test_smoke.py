"""Smoke tests: package importable, config loads, logging configures."""

from __future__ import annotations

import logging

import pytest

import equity_research
from equity_research.config import Settings, get_settings
from equity_research.logging import configure_logging, get_logger


def test_package_has_version() -> None:
    assert isinstance(equity_research.__version__, str)
    assert equity_research.__version__  # non-empty


def test_settings_loads_with_dev_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    # Strip any host env vars so we test the in-code defaults, not the dev's shell.
    for var in ("ENV", "LOG_LEVEL", "LOG_FORMAT"):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.env == "dev"
    assert settings.log_level == "INFO"
    assert settings.log_format == "json"


def test_settings_respects_environment_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("LOG_FORMAT", "console")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.log_level == "DEBUG"
    assert settings.log_format == "console"


def test_configure_logging_sets_root_level() -> None:
    configure_logging(Settings(log_level="WARNING", log_format="json"))
    assert logging.getLogger().level == logging.WARNING


def test_get_logger_returns_usable_logger() -> None:
    log = get_logger("smoke")
    # Don't assert a specific class: structlog's wrapper_class can vary.
    # Just confirm the returned object has the methods we'd actually call.
    for method in ("debug", "info", "warning", "error"):
        assert callable(getattr(log, method))
