"""DB-backed integration tests for the EODHD universe loader.

These tests:

* Use a `respx`-mocked :class:`EodhdClient` so we never hit EODHD.
* Drive the loader against the real test DB (Postgres, migrated to head)
  via the shared ``db_session`` fixture.
* Verify both sides of the universe contract: filter rules and
  upsert idempotency, plus the survivorship-free property (delisted
  rows are kept in ``securities`` with ``delisting_date`` set).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest
import respx
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.config import Settings
from equity_research.data.ingestion.eodhd import EodhdClient
from equity_research.data.ingestion.eodhd.universe import load_universe
from equity_research.data.storage.models import Security, SecurityTicker

from .fixtures import exchange_symbols_us_active, exchange_symbols_us_delisted

pytestmark = pytest.mark.integration

AS_OF = date(2026, 5, 9)


@pytest.fixture
def eodhd_settings(tmp_path: Path) -> Settings:
    return Settings(
        eodhd_api_key="fake-test-key",
        eodhd_base_url="https://eodhd.com/api",
        eodhd_rate_limit_per_second=1000.0,
        eodhd_cache_dir=tmp_path / "eodhd_cache",
    )


def _route_universe(mock: respx.MockRouter) -> None:
    """Two queued responses: first call is active, second is delisted."""
    mock.get("/exchange-symbol-list/US").mock(
        side_effect=[
            httpx.Response(200, json=exchange_symbols_us_active()),
            httpx.Response(200, json=exchange_symbols_us_delisted()),
        ]
    )


def test_load_universe_filters_and_upserts(
    db_session: Session,
    eodhd_settings: Settings,
) -> None:
    with respx.mock(base_url=eodhd_settings.eodhd_base_url) as mock:
        _route_universe(mock)
        with EodhdClient(eodhd_settings) as client:
            stats = load_universe(db_session, client=client, exchange_group="US", as_of=AS_OF)

    # 6 active rows fixture, only 3 in scope (2 NASDAQ common + 1 NYSE preferred);
    # 3 delisted rows fixture, all 3 in scope.
    assert stats.fetched_active == 6
    assert stats.fetched_delisted == 3
    assert stats.after_filter == 6
    assert stats.securities_inserted == 6
    # 3 active rows open a ticker interval; 3 delisted rows get a
    # one-day placeholder closed interval (refined in step 4b).
    assert stats.tickers_inserted == 6
    assert stats.delistings_recorded == 3

    securities = db_session.scalars(sa.select(Security)).all()
    by_isin = {s.isin: s for s in securities if s.isin}

    aapl = by_isin["US0378331005"]
    assert aapl.primary_exchange == "NASDAQ"
    assert aapl.asset_type == "common_stock"
    assert aapl.delisting_date is None

    fb = by_isin["US30303M1027"]
    assert fb.delisting_date == AS_OF
    assert fb.delisting_reason == "other"

    # Filtered-out rows must not be present.
    codes = {t.ticker for t in db_session.scalars(sa.select(SecurityTicker)).all()}
    assert "SPY" not in codes  # ETF dropped
    assert "GARBAGE" not in codes  # PINK dropped
    assert "VTSAX" not in codes  # FUND dropped


def test_load_universe_is_idempotent(
    db_session: Session,
    eodhd_settings: Settings,
) -> None:
    with respx.mock(base_url=eodhd_settings.eodhd_base_url) as mock:
        # Four queued responses across the two runs.
        mock.get("/exchange-symbol-list/US").mock(
            side_effect=[
                httpx.Response(200, json=exchange_symbols_us_active()),
                httpx.Response(200, json=exchange_symbols_us_delisted()),
                httpx.Response(200, json=exchange_symbols_us_active()),
                httpx.Response(200, json=exchange_symbols_us_delisted()),
            ]
        )
        with EodhdClient(eodhd_settings) as client:
            first = load_universe(
                db_session,
                client=client,
                exchange_group="US",
                as_of=AS_OF,
                force_refresh=True,
            )
            db_session.flush()
            second = load_universe(
                db_session,
                client=client,
                exchange_group="US",
                as_of=AS_OF,
                force_refresh=True,
            )

    assert first.securities_inserted == 6
    assert second.securities_inserted == 0
    assert second.tickers_inserted == 0
    # No new delistings on the second pass — the rows were already marked.
    assert second.delistings_recorded == 0


def test_load_universe_resolves_existing_security_by_active_ticker(
    db_session: Session,
    eodhd_settings: Settings,
) -> None:
    """If a security already exists (e.g. seeded by EDGAR step 3) without
    primary_exchange, the loader should attach to it via the active ticker
    rather than inserting a duplicate."""
    pre_existing = Security(
        cik="0000320193",
        name="Apple Inc",
        asset_type="common_stock",
        primary_exchange=None,
    )
    db_session.add(pre_existing)
    db_session.flush()
    db_session.add(
        SecurityTicker(
            security_id=pre_existing.security_id,
            ticker="AAPL",
            valid_from=date(2020, 1, 1),
            valid_to=None,
        )
    )
    db_session.flush()

    with respx.mock(base_url=eodhd_settings.eodhd_base_url) as mock:
        _route_universe(mock)
        with EodhdClient(eodhd_settings) as client:
            stats = load_universe(db_session, client=client, exchange_group="US", as_of=AS_OF)

    db_session.refresh(pre_existing)
    assert pre_existing.primary_exchange == "NASDAQ"
    assert pre_existing.isin == "US0378331005"
    # Loader updated the existing security rather than inserting a new one.
    assert stats.securities_updated >= 1
    aapl_count = db_session.scalar(
        sa.select(sa.func.count(Security.security_id)).where(Security.cik == "0000320193")
    )
    assert aapl_count == 1
