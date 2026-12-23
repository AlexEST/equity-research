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
from equity_research.data.storage.models import (
    CorporateAction,
    CorporateActionType,
    Security,
    SecurityTicker,
)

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


def test_load_universe_rebrand_does_not_delist_active_security(
    db_session: Session,
    eodhd_settings: Settings,
) -> None:
    """EODHD ships META in the active slice and FB in the delisted slice
    with the same ISIN (FB→META rebrand). Resolving the delisted FB row
    by ISIN yields the still-active META security; the loader must
    treat this as a ticker change rather than silently delisting META."""
    shared_isin = "US30303M1027"
    active_payload = [
        {
            "Code": "META",
            "Name": "Meta Platforms Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": shared_isin,
        },
    ]
    delisted_payload = [
        {
            "Code": "FB",
            "Name": "Facebook Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": shared_isin,
        },
    ]
    with respx.mock(base_url=eodhd_settings.eodhd_base_url) as mock:
        mock.get("/exchange-symbol-list/US").mock(
            side_effect=[
                httpx.Response(200, json=active_payload),
                httpx.Response(200, json=delisted_payload),
            ]
        )
        with EodhdClient(eodhd_settings) as client:
            stats = load_universe(db_session, client=client, exchange_group="US", as_of=AS_OF)

    meta = db_session.scalars(sa.select(Security).where(Security.isin == shared_isin)).one()
    assert meta.delisting_date is None
    assert meta.delisting_reason is None
    assert stats.delistings_recorded == 0
    assert stats.ticker_changes_recorded == 1

    tickers = db_session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == meta.security_id)
        .order_by(SecurityTicker.ticker)
    ).all()
    by_ticker = {t.ticker: t for t in tickers}
    # META keeps its open interval; the universe loader does not
    # invent a historical FB row (the active ticker's [sentinel, ∞)
    # would collide with any FB interval inside it on the GIST
    # exclusion). The retired code is preserved via the ticker_change
    # CA payload below.
    assert set(by_ticker) == {"META"}
    assert by_ticker["META"].valid_to is None

    # Ticker change recorded as a corporate action; payload carries the
    # old/new mapping for downstream PIT consumers.
    actions = db_session.scalars(
        sa.select(CorporateAction)
        .where(CorporateAction.security_id == meta.security_id)
        .where(CorporateAction.action_type == CorporateActionType.ticker_change.value)
    ).all()
    assert len(actions) == 1
    assert actions[0].payload == {"old_ticker": "FB", "new_tickers": ["META"]}
    assert actions[0].effective_date == AS_OF


def test_load_universe_rebrand_is_idempotent(
    db_session: Session,
    eodhd_settings: Settings,
) -> None:
    """Re-running the rebrand snapshot must not double-record the
    ticker_change CA or flip the security to delisted."""
    shared_isin = "US30303M1027"
    active_payload = [
        {
            "Code": "META",
            "Name": "Meta Platforms Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": shared_isin,
        },
    ]
    delisted_payload = [
        {
            "Code": "FB",
            "Name": "Facebook Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": shared_isin,
        },
    ]
    with respx.mock(base_url=eodhd_settings.eodhd_base_url) as mock:
        mock.get("/exchange-symbol-list/US").mock(
            side_effect=[
                httpx.Response(200, json=active_payload),
                httpx.Response(200, json=delisted_payload),
                httpx.Response(200, json=active_payload),
                httpx.Response(200, json=delisted_payload),
            ]
        )
        with EodhdClient(eodhd_settings) as client:
            load_universe(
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

    meta = db_session.scalars(sa.select(Security).where(Security.isin == shared_isin)).one()
    assert meta.delisting_date is None
    assert second.ticker_changes_recorded == 0

    actions = db_session.scalars(
        sa.select(CorporateAction)
        .where(CorporateAction.security_id == meta.security_id)
        .where(CorporateAction.action_type == CorporateActionType.ticker_change.value)
    ).all()
    assert len(actions) == 1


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


def _listing(code: str, vendor_type: str, isin: str | None) -> dict[str, str | None]:
    return {
        "Code": code,
        "Name": code,
        "Country": "USA",
        "Exchange": "NYSE",
        "Currency": "USD",
        "Type": vendor_type,
        "Isin": isin,
    }


def _load(session: Session, settings: Settings, active: list[dict[str, str | None]]) -> None:
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/exchange-symbol-list/US").mock(
            side_effect=[httpx.Response(200, json=active), httpx.Response(200, json=[])]
        )
        with EodhdClient(settings) as client:
            load_universe(
                session, client=client, exchange_group="US", as_of=AS_OF, force_refresh=True
            )


def _types_by_ticker(session: Session) -> dict[str, str]:
    rows = session.execute(
        sa.select(SecurityTicker.ticker, Security.asset_type).join(
            Security, Security.security_id == SecurityTicker.security_id
        )
    )
    return {ticker: asset_type for ticker, asset_type in rows}


@pytest.mark.parametrize("common_first", [True, False])
def test_a_preferred_line_with_the_common_isin_does_not_retype_the_common(
    db_session: Session, eodhd_settings: Settings, common_first: bool
) -> None:
    """The vendor stamps JPMorgan's common ISIN on its preferred lines. The
    common stock used to end up typed as preferred, which dropped it, Bank
    of America and U.S. Bancorp from every universe."""
    isin = "US46625H1005"
    listings = [
        _listing("JPM", "Common Stock", isin),
        _listing("JPM-PC", "Preferred Stock", isin),
        _listing("JPM-PD", "Preferred Stock", isin),
    ]
    _load(db_session, eodhd_settings, listings if common_first else listings[::-1])

    assert _types_by_ticker(db_session) == {"JPM": "common_stock"}


def test_a_common_already_stored_as_preferred_is_repaired(
    db_session: Session, eodhd_settings: Settings
) -> None:
    jpmorgan = Security(isin="US46625H1005", name="JPMorgan", asset_type="preferred_stock")
    db_session.add(jpmorgan)
    db_session.flush()
    db_session.add(
        SecurityTicker(security_id=jpmorgan.security_id, ticker="JPM", valid_from=date(1980, 1, 2))
    )
    db_session.flush()

    _load(
        db_session,
        eodhd_settings,
        [
            _listing("JPM", "Common Stock", "US46625H1005"),
            _listing("JPM-PC", "Preferred Stock", "US46625H1005"),
        ],
    )

    assert _types_by_ticker(db_session) == {"JPM": "common_stock"}


def test_lines_that_only_the_vendor_calls_common_are_not_typed_as_common(
    db_session: Session, eodhd_settings: Settings
) -> None:
    codes = ["T", "TBB", "BRK-B", "NEE-P-T", "FLG-PA", "OXY-WT", "BAC-WS-A", "AIIA-U", "HTZWW"]
    _load(db_session, eodhd_settings, [_listing(code, "Common Stock", None) for code in codes])

    assert _types_by_ticker(db_session) == {
        "T": "common_stock",
        "TBB": "other",
        "BRK-B": "common_stock",
        "NEE-P-T": "preferred_stock",
        "FLG-PA": "preferred_stock",
        "OXY-WT": "other",
        "BAC-WS-A": "other",
        "AIIA-U": "other",
        "HTZWW": "other",
    }
