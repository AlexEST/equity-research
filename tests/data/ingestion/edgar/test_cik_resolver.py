"""Unit tests for the CIK resolver.

The resolver is pure-data (registry + overrides come in, decisions go
out), so all tests run against in-memory fixtures — no SEC HTTP, no
Postgres, no parquet. This is why the module is split the way it is.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from equity_research.data.ingestion.edgar.cik_resolver import (
    CikResolver,
    SecRegistry,
    SecurityIdentifiers,
    Source,
    fetch_sec_ticker_registry,
    load_overrides,
)


def _payload(*rows: tuple[int, str, str, str]) -> dict[str, object]:
    """Helper: build a fake SEC ``company_tickers_exchange.json`` payload."""
    return {
        "fields": ["cik", "name", "ticker", "exchange"],
        "data": [list(row) for row in rows],
    }


@pytest.fixture
def sample_registry() -> SecRegistry:
    return SecRegistry.from_payload(
        _payload(
            (320193, "Apple Inc.", "AAPL", "Nasdaq"),
            (789019, "Microsoft Corp.", "MSFT", "Nasdaq"),
            (1067983, "Berkshire Hathaway Inc.", "BRK-A", "NYSE"),
            (1067983, "Berkshire Hathaway Inc.", "BRK-B", "NYSE"),
            (1326801, "Meta Platforms Inc.", "META", "Nasdaq"),
            # OTC entry — should be filtered out.
            (1234567, "Some OTC Co.", "OTCX", "OTC"),
        )
    )


def test_registry_indexes_supported_exchanges(sample_registry: SecRegistry) -> None:
    assert sample_registry.by_ticker == {
        "AAPL": 320193,
        "MSFT": 789019,
        "BRK-A": 1067983,
        "BRK-B": 1067983,
        "META": 1326801,
    }


def test_registry_normalises_dot_to_dash() -> None:
    registry = SecRegistry.from_payload(
        _payload((42, "Dotted Co.", "BRK.B", "NYSE")),
    )
    assert "BRK-B" in registry.by_ticker
    assert registry.by_ticker["BRK-B"] == 42


def test_registry_warns_on_genuine_collision(caplog: pytest.LogCaptureFixture) -> None:
    """Same ticker, different CIKs — should keep last-write but warn."""
    with caplog.at_level("WARNING"):
        registry = SecRegistry.from_payload(
            _payload(
                (111, "First Co.", "DUPE", "NYSE"),
                (222, "Second Co.", "DUPE", "NYSE"),
            )
        )
    assert registry.by_ticker["DUPE"] == 222
    assert any("ticker_collision" in r.message for r in caplog.records)


def test_resolve_current_ticker_match(sample_registry: SecRegistry) -> None:
    resolver = CikResolver(sample_registry, overrides={})
    res = resolver.resolve(
        SecurityIdentifiers(
            security_id=1,
            current_tickers=("AAPL",),
            historical_tickers=(),
            delisting_date=None,
        )
    )
    assert res.cik == 320193
    assert res.source is Source.CURRENT_TICKER
    assert res.matched_ticker == "AAPL"


def test_resolve_historical_ticker_fallback(sample_registry: SecRegistry) -> None:
    """A security whose CURRENT ticker is unknown to SEC but whose
    HISTORICAL ticker (e.g., FB before META rebrand) is known."""
    resolver = CikResolver(sample_registry, overrides={})
    res = resolver.resolve(
        SecurityIdentifiers(
            security_id=2,
            current_tickers=("UNKNOWN",),
            historical_tickers=("META",),
            delisting_date=None,
        )
    )
    assert res.cik == 1326801
    assert res.source is Source.HISTORICAL_TICKER
    assert res.matched_ticker == "META"


def test_resolve_override_wins_over_ticker(sample_registry: SecRegistry) -> None:
    """Override file beats automatic ticker match — the operator has
    authority to correct misidentified tickers."""
    resolver = CikResolver(sample_registry, overrides={3: 999999})
    res = resolver.resolve(
        SecurityIdentifiers(
            security_id=3,
            current_tickers=("AAPL",),  # would match 320193 without override
            historical_tickers=(),
            delisting_date=None,
        )
    )
    assert res.cik == 999999
    assert res.source is Source.OVERRIDE


def test_resolve_delisted_refuses_ticker_match(sample_registry: SecRegistry) -> None:
    """SEC ticker file is current-state; a delisted security's ticker
    may have been reassigned. Refuse to auto-match and require an
    override entry so the operator decides."""
    resolver = CikResolver(sample_registry, overrides={})
    res = resolver.resolve(
        SecurityIdentifiers(
            security_id=4,
            current_tickers=("AAPL",),  # ignored — security is delisted
            historical_tickers=(),
            delisting_date=date(2008, 9, 15),
        )
    )
    assert res.cik is None
    assert res.source is Source.DELISTED_NO_OVERRIDE
    assert res.note is not None
    assert "2008-09-15" in res.note


def test_resolve_delisted_with_override(sample_registry: SecRegistry) -> None:
    """Override is the correct mechanism for delisted issuers."""
    resolver = CikResolver(sample_registry, overrides={5: 806085})  # LEHMAN BROTHERS
    res = resolver.resolve(
        SecurityIdentifiers(
            security_id=5,
            current_tickers=("LEH",),
            historical_tickers=("LEHMQ",),
            delisting_date=date(2008, 9, 15),
        )
    )
    assert res.cik == 806085
    assert res.source is Source.OVERRIDE


def test_resolve_not_found(sample_registry: SecRegistry) -> None:
    resolver = CikResolver(sample_registry, overrides={})
    res = resolver.resolve(
        SecurityIdentifiers(
            security_id=6,
            current_tickers=("NOTREAL",),
            historical_tickers=("ALSONOTREAL",),
            delisting_date=None,
        )
    )
    assert res.cik is None
    assert res.source is Source.NOT_FOUND


def test_load_overrides_parses_csv(tmp_path: Path) -> None:
    path = tmp_path / "cik_overrides.csv"
    path.write_text(
        "security_id,cik,note\n"
        "100,806085,Lehman Brothers - delisted 2008\n"
        "200,12345,Some note with, comma\n",
        encoding="utf-8",
    )
    overrides = load_overrides(path)
    assert overrides == {100: 806085, 200: 12345}


def test_load_overrides_missing_file_returns_empty(tmp_path: Path) -> None:
    assert load_overrides(tmp_path / "does_not_exist.csv") == {}


def test_load_overrides_skips_malformed_rows(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "cik_overrides.csv"
    path.write_text(
        "security_id,cik,note\n"
        "100,806085,ok\n"
        "not-a-number,12345,bad sid\n"
        "200,not-a-number,bad cik\n"
        ",,\n"
        "300,99999,also ok\n",
        encoding="utf-8",
    )
    with caplog.at_level("WARNING"):
        overrides = load_overrides(path)
    assert overrides == {100: 806085, 300: 99999}
    assert sum(1 for r in caplog.records if "overrides.bad_row" in r.message) == 2


def test_fetch_sec_ticker_registry_uses_cache_when_present(tmp_path: Path) -> None:
    """If the cache file exists and ``force_refresh`` is false, no HTTP
    call should fire — the test injects a transport that errors if hit."""
    cache = tmp_path / "company_tickers_exchange.json"
    cache.write_text(
        json.dumps(_payload((320193, "Apple Inc.", "AAPL", "Nasdaq"))),
        encoding="utf-8",
    )

    def _exploding(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("HTTP should not be called when cache exists")

    transport = httpx.MockTransport(_exploding)
    registry = fetch_sec_ticker_registry(
        cache_dir=tmp_path,
        force_refresh=False,
        transport=transport,
    )
    assert registry.by_ticker == {"AAPL": 320193}


def test_fetch_sec_ticker_registry_writes_cache_on_miss(tmp_path: Path) -> None:
    payload = _payload((789019, "Microsoft Corp.", "MSFT", "Nasdaq"))

    def _serve(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(_serve)
    registry = fetch_sec_ticker_registry(
        cache_dir=tmp_path,
        force_refresh=False,
        transport=transport,
    )
    assert registry.by_ticker == {"MSFT": 789019}
    # Subsequent call must read from disk, not HTTP.
    assert (tmp_path / "company_tickers_exchange.json").exists()
