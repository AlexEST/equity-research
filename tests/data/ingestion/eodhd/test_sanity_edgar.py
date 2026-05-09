"""DB+parquet integration test for the EDGAR sanity report."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd import (
    PRICES_SCHEMA,
    PricesStorage,
    run_edgar_sanity_check,
)
from equity_research.data.storage.models import (
    FundamentalsFact,
    MetricDefinition,
    Security,
    SecurityTicker,
)

pytestmark = pytest.mark.integration


def _shares_metric_id(session: Session) -> int:
    metric_id = session.scalar(
        sa.select(MetricDefinition.metric_id).where(MetricDefinition.name == "shares_outstanding")
    )
    assert metric_id is not None, "seed migration must populate shares_outstanding"
    return metric_id


def _seed_security_with_ticker(session: Session, ticker: str, exchange: str = "NASDAQ") -> Security:
    sec = Security(
        name=f"{ticker} Inc",
        asset_type="common_stock",
        primary_exchange=exchange,
    )
    session.add(sec)
    session.flush()
    session.add(
        SecurityTicker(
            security_id=sec.security_id,
            ticker=ticker,
            valid_from=date(2020, 1, 1),
            valid_to=None,
        )
    )
    session.flush()
    return sec


def _seed_bar(
    storage: PricesStorage, security_id: int, ticker: str, bar_date: date, close: float
) -> None:
    frame = pl.DataFrame(
        {
            "security_id": [security_id],
            "ticker": [ticker],
            "date": [bar_date],
            "open": [close],
            "high": [close],
            "low": [close],
            "close": [close],
            "volume": [1000],
            "adjusted_close": [close],
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def test_sanity_report_joins_facts_to_prices(
    db_session: Session,
    tmp_path: Path,
) -> None:
    aapl = _seed_security_with_ticker(db_session, "AAPL")
    metric_id = _shares_metric_id(db_session)
    db_session.add(
        FundamentalsFact(
            security_id=aapl.security_id,
            metric_id=metric_id,
            period_end=date(2024, 9, 28),
            filing_date=date(2024, 11, 1),
            value=Decimal("15000000000"),
        )
    )
    db_session.flush()

    storage = PricesStorage(tmp_path / "parquet")
    _seed_bar(storage, aapl.security_id, "AAPL", date(2024, 9, 27), 230.0)
    _seed_bar(storage, aapl.security_id, "AAPL", date(2024, 11, 1), 222.0)

    stats = run_edgar_sanity_check(db_session, storage, output_dir=tmp_path / "reports")
    assert stats.rows_written == 1
    assert stats.output_path is not None
    df = pl.read_csv(stats.output_path)
    assert df.height == 1
    row = df.row(0, named=True)
    assert row["ticker"] == "AAPL"
    assert row["shares_outstanding"] == 15_000_000_000
    assert row["close_at_period_end"] == 230.0
    assert row["close_at_filing_date"] == 222.0
    assert row["market_cap_at_period_end"] == 230.0 * 15_000_000_000
    assert row["market_cap_at_filing_date"] == 222.0 * 15_000_000_000


def test_sanity_counts_securities_with_no_prices(
    db_session: Session,
    tmp_path: Path,
) -> None:
    sec = _seed_security_with_ticker(db_session, "NEWCO")
    metric_id = _shares_metric_id(db_session)
    db_session.add(
        FundamentalsFact(
            security_id=sec.security_id,
            metric_id=metric_id,
            period_end=date(2024, 6, 30),
            filing_date=date(2024, 8, 5),
            value=Decimal("1000000"),
        )
    )
    db_session.flush()

    storage = PricesStorage(tmp_path / "parquet")  # nothing written
    stats = run_edgar_sanity_check(db_session, storage, output_dir=tmp_path / "reports")
    assert stats.rows_written == 0
    assert stats.securities_with_no_prices == 1
