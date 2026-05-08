"""Shared pytest fixtures.

Kept minimal; per-domain fixtures live alongside the tests that use them.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from equity_research.config import get_settings


@pytest.fixture(autouse=True)
def _isolate_settings_cache() -> Iterator[None]:
    """Reset the cached :func:`get_settings` between tests so env-var
    ``monkeypatch`` calls in one test never leak into another.
    """
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
