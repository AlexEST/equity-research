"""End-to-end DB+parquet test for the prices loader.

Drives one ticker through the pipeline against a real Postgres
(test DB) and a temp parquet root, with the EODHD HTTP layer mocked
via ``respx``.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import httpx
import polars as pl
import pytest
import respx
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.config import Settings
from equity_research.data.ingestion.eodhd import EodhdClient, PricesStorage
from equity_research.data.ingestion.eodhd.prices_loader import (
    PricesIngestionError,
    ingest_prices_for_ticker,
)
from equity_research.data.storage.models import (
    CorporateAction,
    Security,
    SecurityTicker,
)

pytestmark = pytest.mark.integration


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        eodhd_api_key="fake-key",
        eodhd_base_url="https://eodhd.com/api",
        eodhd_rate_limit_per_second=1000.0,
        eodhd_cache_dir=tmp_path / "cache",
        parquet_dir=tmp_path / "parquet",
    )


def _seed_active_security(session: Session, *, ticker: str, exchange: str) -> Security:
    """Mirror what the universe loader writes: a sentinel ``valid_from``
    on the open ticker interval that the prices loader then refines."""
    sec = Security(
        name="Test Issuer",
        asset_type="common_stock",
        primary_exchange=exchange,
    )
    session.add(sec)
    session.flush()
    session.add(
        SecurityTicker(
            security_id=sec.security_id,
            ticker=ticker,
            valid_from=date(1970, 1, 1),
            valid_to=None,
        )
    )
    session.flush()
    return sec


def _route(mock: respx.MockRouter) -> None:
    """Stand in for AAPL with two raw bars and one 4-for-1 split."""
    eod = [
        {
            "date": "2020-08-28",
            "open": 500.0,
            "high": 510.0,
            "low": 495.0,
            "close": 504.0,
            "adjusted_close": 126.0,
            "volume": 1000,
        },
        {
            "date": "2020-08-31",
            "open": 127.0,
            "high": 128.0,
            "low": 125.0,
            "close": 127.0,
            "adjusted_close": 127.0,
            "volume": 1000,
        },
    ]
    splits = [{"date": "2020-08-31", "split": "4.000000/1.000000"}]
    dividends: list[dict[str, object]] = []

    mock.get("/eod/AAPL.US").mock(return_value=httpx.Response(200, json=eod))
    mock.get("/splits/AAPL.US").mock(return_value=httpx.Response(200, json=splits))
    mock.get("/div/AAPL.US").mock(return_value=httpx.Response(200, json=dividends))


def test_ingest_writes_parquet_and_recomputes_adj_close(
    db_session: Session,
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    sec = _seed_active_security(db_session, ticker="AAPL", exchange="NASDAQ")

    storage = PricesStorage(settings.parquet_dir)
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        _route(mock)
        with EodhdClient(settings) as client:
            stats = ingest_prices_for_ticker(
                db_session,
                client=client,
                storage=storage,
                ticker="AAPL",
                exchange_group="US",
                primary_exchange="NASDAQ",
            )

    assert stats.bars == 2
    assert stats.ca.splits_inserted == 1
    assert stats.ca.dividends_inserted == 0

    # Parquet content — adjusted_close is the vendor-supplied value.
    history = storage.read_security(sec.security_id)
    assert history.height == 2
    pre_split = history.filter(pl.col("date") == date(2020, 8, 28))
    assert pre_split["close"].to_list() == [504.0]
    assert pre_split["adjusted_close"].to_list() == [126.0]
    on_split = history.filter(pl.col("date") == date(2020, 8, 31))
    assert on_split["adjusted_close"].to_list() == [127.0]

    # CA persisted in the bitemporal table
    ca_rows = db_session.scalars(
        sa.select(CorporateAction).where(CorporateAction.security_id == sec.security_id)
    ).all()
    assert len(ca_rows) == 1
    assert ca_rows[0].payload == {"ratio_to": 4.0, "ratio_from": 1.0}


def test_ingest_is_idempotent(db_session: Session, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    sec = _seed_active_security(db_session, ticker="AAPL", exchange="NASDAQ")
    storage = PricesStorage(settings.parquet_dir)

    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        # Two passes; respx will replay cached responses on the second
        # via the on-disk cache, so we don't need to enqueue extra
        # responses here.
        _route(mock)
        with EodhdClient(settings) as client:
            ingest_prices_for_ticker(
                db_session,
                client=client,
                storage=storage,
                ticker="AAPL",
                exchange_group="US",
                primary_exchange="NASDAQ",
            )
            stats2 = ingest_prices_for_ticker(
                db_session,
                client=client,
                storage=storage,
                ticker="AAPL",
                exchange_group="US",
                primary_exchange="NASDAQ",
            )

    # Second pass: CAs already there, no new inserts.
    assert stats2.ca.splits_inserted == 0
    assert stats2.ca.splits_skipped_existing == 1
    # Parquet still has exactly two rows for this security.
    assert storage.read_security(sec.security_id).height == 2


def test_ingest_raises_when_no_security_for_ticker(
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Resolution fails before any HTTP call, so no respx mock is needed."""
    settings = _settings(tmp_path)
    storage = PricesStorage(settings.parquet_dir)
    with EodhdClient(settings) as client, pytest.raises(PricesIngestionError):
        ingest_prices_for_ticker(
            db_session,
            client=client,
            storage=storage,
            ticker="NONEXISTENT",
            exchange_group="US",
            primary_exchange="NASDAQ",
        )


def test_ingest_refines_open_ticker_valid_from(
    db_session: Session,
    tmp_path: Path,
) -> None:
    """The universe loader writes a sentinel ``valid_from`` on the open
    interval (it has no per-row trading-window date). The prices loader
    must tighten it to the first observed /eod bar so PIT lookups by
    ticker on any date in the trading window resolve correctly."""
    settings = _settings(tmp_path)
    sec = _seed_active_security(db_session, ticker="AAPL", exchange="NASDAQ")

    storage = PricesStorage(settings.parquet_dir)
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        _route(mock)
        with EodhdClient(settings) as client:
            stats = ingest_prices_for_ticker(
                db_session,
                client=client,
                storage=storage,
                ticker="AAPL",
                exchange_group="US",
                primary_exchange="NASDAQ",
            )

    assert stats.ticker_window_refined is True
    open_row = db_session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == sec.security_id)
        .where(SecurityTicker.valid_to.is_(None))
    ).one()
    assert open_row.valid_from == date(2020, 8, 28)


def test_ingest_refines_delisting_date_and_ticker_window(
    db_session: Session,
    tmp_path: Path,
) -> None:
    """4a wrote a placeholder one-day closed ticker for a delisted issuer
    without ISIN; 4b should expand it to the real /eod first/last range
    and pull the delisting_date back to the last bar."""
    settings = _settings(tmp_path)
    today = date(2026, 5, 9)
    sec = Security(
        name="Old Co",
        asset_type="common_stock",
        primary_exchange="NASDAQ",
        delisting_date=today,
        delisting_reason="other",
    )
    db_session.add(sec)
    db_session.flush()
    db_session.add(
        SecurityTicker(
            security_id=sec.security_id,
            ticker="AAPL",
            valid_from=today - timedelta(days=1),
            valid_to=today,
        )
    )
    db_session.flush()

    storage = PricesStorage(settings.parquet_dir)
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        _route(mock)
        with EodhdClient(settings) as client:
            stats = ingest_prices_for_ticker(
                db_session,
                client=client,
                storage=storage,
                ticker="AAPL",
                exchange_group="US",
                primary_exchange="NASDAQ",
            )

    db_session.refresh(sec)
    assert stats.delisting_date_refined is True
    assert stats.ticker_window_refined is True
    assert sec.delisting_date == date(2020, 8, 31)
    placeholder = db_session.scalars(
        sa.select(SecurityTicker).where(SecurityTicker.security_id == sec.security_id)
    ).one()
    assert placeholder.valid_from == date(2020, 8, 28)
    assert placeholder.valid_to == date(2020, 9, 1)
