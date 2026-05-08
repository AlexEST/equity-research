"""Unit tests for :class:`EdgarClient` and the rate limiter.

Network is mocked via ``respx`` so these tests are hermetic and fast. The
rate-limiter timing test uses real wall-clock time but with a tiny
budget (4 tokens at 50 rps = ~80 ms), which keeps the suite snappy.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import pytest
import respx

from equity_research.config import Settings
from equity_research.data.ingestion.edgar.client import (
    EdgarClient,
    EdgarHTTPError,
    RateLimiter,
)

# --------------------------- RateLimiter ---------------------------------


def test_rate_limiter_rejects_non_positive_rate() -> None:
    with pytest.raises(ValueError, match="positive"):
        RateLimiter(rate=0)


def test_rate_limiter_initial_burst_is_capacity() -> None:
    """First N tokens (where N == capacity) should be acquired without delay."""
    limiter = RateLimiter(rate=50.0, capacity=4.0)
    start = time.monotonic()
    for _ in range(4):
        limiter.acquire()
    assert time.monotonic() - start < 0.05  # well under refill interval


def test_rate_limiter_throttles_beyond_capacity() -> None:
    """The (capacity+1)-th acquisition must wait for ~1/rate seconds."""
    rate = 50.0
    limiter = RateLimiter(rate=rate, capacity=2.0)
    limiter.acquire()
    limiter.acquire()
    start = time.monotonic()
    limiter.acquire()
    elapsed = time.monotonic() - start
    # Lower bound: at least the inter-token interval. Upper bound is loose
    # because Windows time.sleep() can overshoot, especially under CI load.
    assert elapsed >= 1.0 / rate * 0.8


# --------------------------- EdgarClient ---------------------------------


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        edgar_base_url="https://data.sec.gov",
        edgar_user_agent="Test Agent test@example.com",
        edgar_rate_limit_per_second=1000.0,  # high to avoid throttling waits
        edgar_cache_dir=tmp_path / "edgar_cache",
    )


def test_client_fetches_and_caches_company_facts(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    payload = {"cik": 320193, "facts": {"us-gaap": {}}}

    with respx.mock(base_url=settings.edgar_base_url) as mock:
        route = mock.get("/api/xbrl/companyfacts/CIK0000320193.json").mock(
            return_value=httpx.Response(200, json=payload)
        )
        with EdgarClient(settings) as client:
            first = client.fetch_company_facts(320193)
            second = client.fetch_company_facts(320193)

    assert first == payload == second
    # Cached: only one network call even though we called fetch twice.
    assert route.call_count == 1
    cache_file = settings.edgar_cache_dir / "companyfacts" / "CIK0000320193.json"
    assert cache_file.exists()
    assert json.loads(cache_file.read_text(encoding="utf-8")) == payload


def test_client_force_refresh_bypasses_cache(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    cache_file = settings.edgar_cache_dir / "submissions" / "CIK0000000001.json"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps({"cik": 1, "name": "stale"}))

    fresh = {"cik": 1, "name": "fresh", "tickers": [], "exchanges": []}
    with respx.mock(base_url=settings.edgar_base_url) as mock:
        mock.get("/submissions/CIK0000000001.json").mock(
            return_value=httpx.Response(200, json=fresh)
        )
        with EdgarClient(settings) as client:
            cached = client.fetch_submissions(1)
            refreshed = client.fetch_submissions(1, force_refresh=True)

    assert cached["name"] == "stale"
    assert refreshed["name"] == "fresh"
    assert json.loads(cache_file.read_text(encoding="utf-8")) == fresh


def test_client_retries_on_429_then_succeeds(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    payload = {"cik": 1, "facts": {"us-gaap": {}}}

    with respx.mock(base_url=settings.edgar_base_url) as mock:
        route = mock.get("/api/xbrl/companyfacts/CIK0000000001.json").mock(
            side_effect=[
                httpx.Response(429),
                httpx.Response(200, json=payload),
            ]
        )
        with EdgarClient(settings) as client:
            # Use a tiny rate-limit budget (we already overrode rate_limit
            # in _settings); the retry path inserts time.sleep regardless,
            # so we keep the assertion focused on correctness, not timing.
            result = client.fetch_company_facts(1)

    assert result == payload
    assert route.call_count == 2


def test_client_raises_immediately_on_404(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with respx.mock(base_url=settings.edgar_base_url) as mock:
        route = mock.get("/submissions/CIK0009999999.json").mock(return_value=httpx.Response(404))
        with EdgarClient(settings) as client, pytest.raises(EdgarHTTPError) as exc:
            client.fetch_submissions(9999999)

    assert exc.value.status_code == 404
    assert route.call_count == 1  # 404 is permanent → no retries


def test_client_atomic_write_does_not_leave_tmp_files(tmp_path: Path) -> None:
    """The cache write goes through a .tmp file; on success the .tmp must
    be renamed away so no orphan files litter the cache directory."""
    settings = _settings(tmp_path)
    payload = {"cik": 1, "facts": {"us-gaap": {}}}
    with respx.mock(base_url=settings.edgar_base_url) as mock:
        mock.get("/api/xbrl/companyfacts/CIK0000000001.json").mock(
            return_value=httpx.Response(200, json=payload)
        )
        with EdgarClient(settings) as client:
            client.fetch_company_facts(1)

    cache_dir = settings.edgar_cache_dir / "companyfacts"
    leftover = list(cache_dir.glob("*.tmp"))
    assert leftover == []
