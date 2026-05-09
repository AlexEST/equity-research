"""Unit tests for :class:`EodhdClient` and its rate limiter.

Network is mocked via ``respx`` so these tests are hermetic and fast.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import pytest
import respx

from equity_research.config import Settings
from equity_research.data.ingestion.eodhd.client import (
    EodhdClient,
    EodhdHTTPError,
    RateLimiter,
)

from .fixtures import eod_aapl, exchange_symbols_us_active

# --------------------------- RateLimiter ---------------------------------


def test_rate_limiter_rejects_non_positive_rate() -> None:
    with pytest.raises(ValueError, match="positive"):
        RateLimiter(rate=0)


def test_rate_limiter_initial_burst_is_capacity() -> None:
    limiter = RateLimiter(rate=50.0, capacity=4.0)
    start = time.monotonic()
    for _ in range(4):
        limiter.acquire()
    assert time.monotonic() - start < 0.05


def test_rate_limiter_throttles_beyond_capacity() -> None:
    rate = 50.0
    limiter = RateLimiter(rate=rate, capacity=2.0)
    limiter.acquire()
    limiter.acquire()
    start = time.monotonic()
    limiter.acquire()
    elapsed = time.monotonic() - start
    assert elapsed >= 1.0 / rate * 0.8


# --------------------------- EodhdClient ---------------------------------


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        eodhd_api_key="fake-test-key",
        eodhd_base_url="https://eodhd.com/api",
        eodhd_rate_limit_per_second=1000.0,
        eodhd_cache_dir=tmp_path / "eodhd_cache",
    )


def test_client_rejects_empty_api_key(tmp_path: Path) -> None:
    settings = Settings(
        eodhd_api_key="",
        eodhd_cache_dir=tmp_path / "eodhd_cache",
    )
    with pytest.raises(ValueError, match="EODHD_API_KEY"):
        EodhdClient(settings)


def test_client_fetches_and_caches_eod(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    payload = eod_aapl()

    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        route = mock.get("/eod/AAPL.US").mock(return_value=httpx.Response(200, json=payload))
        with EodhdClient(settings) as client:
            first = client.fetch_eod("AAPL", "US")
            second = client.fetch_eod("AAPL", "US")

    assert first == payload == second
    assert route.call_count == 1
    cache_files = list((settings.eodhd_cache_dir / "eod").glob("*.json"))
    assert len(cache_files) == 1
    assert json.loads(cache_files[0].read_text(encoding="utf-8")) == payload


def test_client_force_refresh_bypasses_cache(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    cache_path = settings.eodhd_cache_dir / "exchange_symbols" / "US_active.json"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps(
            [
                {
                    "Code": "STALE",
                    "Name": "stale row",
                    "Country": "USA",
                    "Exchange": "NYSE",
                    "Currency": "USD",
                    "Type": "Common Stock",
                    "Isin": None,
                }
            ]
        )
    )

    fresh = exchange_symbols_us_active()
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/exchange-symbol-list/US").mock(return_value=httpx.Response(200, json=fresh))
        with EodhdClient(settings) as client:
            cached = client.fetch_exchange_symbols("US", delisted=False)
            refreshed = client.fetch_exchange_symbols("US", delisted=False, force_refresh=True)

    assert cached[0]["Code"] == "STALE"
    assert refreshed == fresh


def test_client_retries_on_429_then_succeeds(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    payload = eod_aapl()
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        route = mock.get("/eod/AAPL.US").mock(
            side_effect=[
                httpx.Response(429),
                httpx.Response(200, json=payload),
            ]
        )
        with EodhdClient(settings) as client:
            result = client.fetch_eod("AAPL", "US")
    assert result == payload
    assert route.call_count == 2


def test_client_does_not_retry_on_403(tmp_path: Path) -> None:
    """403 means the endpoint is not in the user's plan; retries waste budget."""
    settings = _settings(tmp_path)
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        route = mock.get("/eod/AAPL.US").mock(return_value=httpx.Response(403, text="Forbidden"))
        with EodhdClient(settings) as client, pytest.raises(EodhdHTTPError) as exc:
            client.fetch_eod("AAPL", "US")
    assert exc.value.status_code == 403
    assert route.call_count == 1


def test_client_raises_immediately_on_404(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        route = mock.get("/eod/UNKNOWN.US").mock(return_value=httpx.Response(404))
        with EodhdClient(settings) as client, pytest.raises(EodhdHTTPError) as exc:
            client.fetch_eod("UNKNOWN", "US")
    assert exc.value.status_code == 404
    assert route.call_count == 1


def test_client_active_and_delisted_use_distinct_caches(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    active = exchange_symbols_us_active()
    delisted = [
        {
            "Code": "FB",
            "Name": "Facebook Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": "US30303M1027",
        },
    ]
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        # respx matches on path; both calls hit the same route, so
        # we side_effect them in invocation order.
        mock.get("/exchange-symbol-list/US").mock(
            side_effect=[
                httpx.Response(200, json=active),
                httpx.Response(200, json=delisted),
            ]
        )
        with EodhdClient(settings) as client:
            got_active = client.fetch_exchange_symbols("US", delisted=False)
            got_delisted = client.fetch_exchange_symbols("US", delisted=True)
    assert got_active == active
    assert got_delisted == delisted
    cache_dir = settings.eodhd_cache_dir / "exchange_symbols"
    assert (cache_dir / "US_active.json").exists()
    assert (cache_dir / "US_delisted.json").exists()


def test_client_atomic_write_does_not_leave_tmp_files(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    payload = eod_aapl()
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/eod/AAPL.US").mock(return_value=httpx.Response(200, json=payload))
        with EodhdClient(settings) as client:
            client.fetch_eod("AAPL", "US")
    leftover = list((settings.eodhd_cache_dir / "eod").glob("*.tmp"))
    assert leftover == []


def test_client_rejects_non_list_payload(tmp_path: Path) -> None:
    """All EODHD endpoints we use return lists; an object is a server bug."""
    settings = _settings(tmp_path)
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/eod/AAPL.US").mock(
            return_value=httpx.Response(200, json={"unexpected": "object"})
        )
        with EodhdClient(settings) as client, pytest.raises(EodhdHTTPError, match="non-list"):
            client.fetch_eod("AAPL", "US")
