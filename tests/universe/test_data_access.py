"""DB+parquet integration tests for :class:`UniverseDataReader`.

The reader is the only place where PIT correctness can be subverted —
the rule layer is pure in the candidates it receives. These tests
seal the cutoff semantics:

* ``close`` and the ADV window are taken at or before ``as_of - 1``.
* ``shares_outstanding`` is the latest filing with
  ``filing_date < as_of``.
* Securities whose ``delisting_date`` falls on or before ``as_of`` are
  not returned.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage
from equity_research.data.storage.models import (
    FundamentalsFact,
    MetricDefinition,
    Security,
    SecurityTicker,
)
from equity_research.universe.data_access import UniverseDataReader

pytestmark = pytest.mark.integration


def _seed_security(
    session: Session,
    *,
    name: str,
    asset_type: str = "common_stock",
    delisting_date: date | None = None,
) -> Security:
    sec = Security(
        name=name,
        asset_type=asset_type,
        primary_exchange="NASDAQ",
        delisting_date=delisting_date,
        delisting_reason="other" if delisting_date is not None else None,
    )
    session.add(sec)
    session.flush()
    session.add(
        SecurityTicker(
            security_id=sec.security_id,
            ticker=name[:6].upper(),
            valid_from=date(2010, 1, 1),
            valid_to=delisting_date,
        )
    )
    session.flush()
    return sec


def _seed_bars(
    storage: PricesStorage,
    *,
    security_id: int,
    ticker: str,
    bars: list[tuple[date, float, int]],
) -> None:
    """Bars: list of (date, close, volume)."""
    if not bars:
        return
    frame = pl.DataFrame(
        {
            "security_id": [security_id] * len(bars),
            "ticker": [ticker] * len(bars),
            "date": [b[0] for b in bars],
            "open": [b[1] for b in bars],
            "high": [b[1] for b in bars],
            "low": [b[1] for b in bars],
            "close": [b[1] for b in bars],
            "volume": [b[2] for b in bars],
            "adjusted_close": [b[1] for b in bars],
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def _shares_metric_id(session: Session) -> int:
    metric_id = session.scalar(
        sa.select(MetricDefinition.metric_id).where(MetricDefinition.name == "shares_outstanding")
    )
    assert metric_id is not None
    return metric_id


def _seed_shares_fact(
    session: Session,
    *,
    security_id: int,
    period_end: date,
    filing_date: date,
    shares: float,
) -> None:
    session.add(
        FundamentalsFact(
            security_id=security_id,
            metric_id=_shares_metric_id(session),
            period_end=period_end,
            filing_date=filing_date,
            value=Decimal(str(shares)),
        )
    )
    session.flush()


def test_reader_assembles_pit_inputs(db_session: Session, tmp_path: Path) -> None:
    aapl = _seed_security(db_session, name="Apple Inc")
    storage = PricesStorage(tmp_path / "parquet")
    bars = [(date(2024, 1, 1) + timedelta(days=i), 100.0 + i, 1_000_000) for i in range(120)]
    _seed_bars(storage, security_id=aapl.security_id, ticker="AAPL", bars=bars)
    _seed_shares_fact(
        db_session,
        security_id=aapl.security_id,
        period_end=date(2024, 3, 31),
        filing_date=date(2024, 4, 25),
        shares=15_000_000_000.0,
    )

    reader = UniverseDataReader(db_session, storage)
    candidates = reader.list_candidates(as_of=date(2024, 5, 15))
    assert len(candidates) == 1
    c = candidates[0]
    assert c.security_id == aapl.security_id
    assert c.delisting_date is None
    assert c.listing_first_bar == date(2024, 1, 1)
    assert c.shares_outstanding == 15_000_000_000.0
    # close at t-1 (2024-05-14): index 134 doesn't exist; bars run to day 119.
    # The latest bar with date <= 2024-05-14 is bars[119] = day 119 = 2024-04-29.
    # close = 100 + 119 = 219.
    assert c.close_t_minus_1 == 219.0
    # ADV over 60 trading days ending at t-1: mean of closes for bars[60..119].
    expected_adv = sum((100.0 + i) * 1_000_000 for i in range(60, 120)) / 60
    assert c.adv_60d == pytest.approx(expected_adv)


def test_reader_excludes_dead_securities(db_session: Session, tmp_path: Path) -> None:
    """``delisting_date <= as_of`` should drop the security from the
    candidate list (the rule layer also enforces this, but the data
    layer is the cheap place to filter)."""
    _seed_security(db_session, name="Old Co", delisting_date=date(2020, 6, 15))
    alive = _seed_security(db_session, name="New Co")

    storage = PricesStorage(tmp_path / "parquet")
    reader = UniverseDataReader(db_session, storage)
    cands = reader.list_candidates(as_of=date(2020, 7, 1))
    assert {c.security_id for c in cands} == {alive.security_id}


def test_reader_pit_shares_uses_latest_filing_before_as_of(
    db_session: Session, tmp_path: Path
) -> None:
    aapl = _seed_security(db_session, name="Apple Inc")
    _seed_shares_fact(
        db_session,
        security_id=aapl.security_id,
        period_end=date(2023, 12, 31),
        filing_date=date(2024, 1, 30),
        shares=15_500_000_000.0,
    )
    _seed_shares_fact(
        db_session,
        security_id=aapl.security_id,
        period_end=date(2024, 3, 31),
        filing_date=date(2024, 4, 25),
        shares=15_300_000_000.0,
    )
    # A later filing whose filing_date is AFTER as_of must not be picked.
    _seed_shares_fact(
        db_session,
        security_id=aapl.security_id,
        period_end=date(2024, 6, 30),
        filing_date=date(2024, 7, 25),
        shares=15_100_000_000.0,
    )

    storage = PricesStorage(tmp_path / "parquet")
    reader = UniverseDataReader(db_session, storage)
    cands = reader.list_candidates(as_of=date(2024, 5, 1))
    assert len(cands) == 1
    assert cands[0].shares_outstanding == 15_300_000_000.0
