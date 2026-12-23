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

from equity_research.data.factors.mcap_panel import MCapPanel
from equity_research.data.ingestion.eodhd.storage import (
    PRICES_SCHEMA,
    PriceHistory,
    PriceScope,
    PricesStorage,
)
from equity_research.data.storage.models import (
    CorporateAction,
    FundamentalsFact,
    MetricDefinition,
    Security,
    SecurityTicker,
)
from equity_research.universe.data_access import (
    UniverseDataReader,
    UniverseDataReaderPrefetched,
    price_scope,
)
from equity_research.universe.rules import UniverseBuilder, UniverseConfig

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
    adjusted_closes: list[float] | None = None,
) -> None:
    """Bars: list of (date, close, volume).

    ``adjusted_closes``: optional per-bar override for the
    ``adjusted_close`` column. Defaults to ``close`` (no split or
    dividend adjustment), matching the SAMPLE_ROSTER pattern. Tests
    exercising the EODHD split-adjustment convention should pass
    explicit values.
    """
    if not bars:
        return
    if adjusted_closes is None:
        adjusted_closes = [b[1] for b in bars]
    if len(adjusted_closes) != len(bars):
        raise ValueError("adjusted_closes length must match bars length")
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
            "adjusted_close": adjusted_closes,
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def _shares_metric_id(session: Session) -> int:
    metric_id = session.scalar(
        sa.select(MetricDefinition.metric_id).where(
            MetricDefinition.name == "shares_outstanding_cover"
        )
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


def test_adv_uses_adjusted_close_x_volume_after_a_split(
    db_session: Session, tmp_path: Path
) -> None:
    """EODHD convention: ``close`` is raw historical, ``volume`` is
    back-adjusted to current shares, and ``adjusted_close`` is back-
    adjusted to the current-share frame. The correct economic dollar
    volume is therefore ``adjusted_close * volume`` — both in the same
    frame. The pre-fix code used ``close * volume`` and over-stated
    ADV by the cumulative split ratio on pre-split bars.

    This test seeds a 60-bar window where a 10:1 split happens halfway
    through: pre-split bars have raw close $1000 and adjusted close
    $100 (the split factor); post-split bars have both at $100. The
    expected ADV is uniform across the window — every bar contributes
    the same ``$100 * 1M = $100M``. Under the buggy formula pre-split
    bars would contribute ``$1000 * 1M = $1B`` and inflate ADV by 5.5x.
    """
    sec = _seed_security(db_session, name="Splitter")
    storage = PricesStorage(tmp_path / "parquet")
    pre_split = [
        (date(2024, 1, 1) + timedelta(days=i), 1000.0, 1_000_000)
        for i in range(30)
    ]
    post_split = [
        (date(2024, 1, 31) + timedelta(days=i), 100.0, 1_000_000)
        for i in range(30)
    ]
    adj_closes = [100.0] * 60
    _seed_bars(
        storage,
        security_id=sec.security_id,
        ticker="SPLT",
        bars=pre_split + post_split,
        adjusted_closes=adj_closes,
    )

    reader = UniverseDataReader(db_session, storage)
    cands = reader.list_candidates(as_of=date(2024, 4, 1))
    assert len(cands) == 1
    # Each bar contributes adj_close * volume = $100 * 1M = $100M;
    # mean across 60 bars is $100M.
    assert cands[0].adv_60d == pytest.approx(100_000_000.0)


def test_adv_drops_vendor_sentinel_bars(
    db_session: Session, tmp_path: Path
) -> None:
    """A small number of repeatedly reverse-split micro-caps ship with
    ``adjusted_close = 999_999.9999`` — a vendor placeholder. Including
    those bars in ADV gives nonsense (trillions of dollars per day).
    The reader detects them via the ``adjusted_close / close`` ratio
    and skips them. With fewer than 60 usable bars, ADV is undefined
    (None) rather than under-stated.
    """
    sec = _seed_security(db_session, name="Sentinel Co")
    storage = PricesStorage(tmp_path / "parquet")
    bars = [
        (date(2024, 1, 1) + timedelta(days=i), 1.0, 1_000_000)
        for i in range(60)
    ]
    # First 10 bars carry the vendor sentinel.
    adj_closes = [999_999.9999] * 10 + [1.0] * 50
    _seed_bars(
        storage,
        security_id=sec.security_id,
        ticker="SENT",
        bars=bars,
        adjusted_closes=adj_closes,
    )

    reader = UniverseDataReader(db_session, storage)
    cands = reader.list_candidates(as_of=date(2024, 3, 15))
    assert len(cands) == 1
    # Sentinel-filtered window is only 50 bars; ADV refuses to compute.
    assert cands[0].adv_60d is None
    # close at t-1 remains valid (raw close, no sentinel involvement).
    assert cands[0].close_t_minus_1 == 1.0


def test_both_readers_and_the_mcap_panel_agree(db_session: Session, tmp_path: Path) -> None:
    """Two issuers that file on different days, one of which then splits."""
    steady, splitting = _seed_security(db_session, name="A"), _seed_security(db_session, name="B")
    storage = PricesStorage(tmp_path / "parquet")
    first_day, split_day, as_of = date(2024, 1, 1), date(2024, 3, 20), date(2024, 4, 1)
    for security in (steady, splitting):
        _seed_bars(
            storage,
            security_id=security.security_id,
            ticker=security.name,
            bars=[(first_day + timedelta(days=i), 100.0, 10) for i in range(90)],
        )
    for security, filing_date in ((steady, date(2024, 2, 1)), (splitting, date(2024, 3, 1))):
        _seed_shares_fact(
            db_session,
            security_id=security.security_id,
            period_end=date(2024, 1, 31),
            filing_date=filing_date,
            shares=5e9,
        )
    db_session.add(
        CorporateAction(
            security_id=splitting.security_id,
            action_type="stock_split",
            effective_date=split_day,
            knowable_date=split_day,
            payload={"ratio_to": 2.0, "ratio_from": 1.0},
            source="test",
        )
    )
    db_session.flush()

    expected = {steady.security_id: 5e9, splitting.security_id: 10e9}
    for reader in (
        UniverseDataReader(db_session, storage),
        UniverseDataReaderPrefetched(db_session, storage),
    ):
        shares = {c.security_id: c.shares_outstanding for c in reader.list_candidates(as_of)}
        assert shares == expected
    caps = MCapPanel.build(session=db_session, storage=storage).lookup(as_of, list(expected))
    assert caps == {security_id: 100.0 * count for security_id, count in expected.items()}


def test_the_price_scope_leaves_the_universe_unchanged(db_session: Session, tmp_path: Path) -> None:
    """Only a security with a share count can clear the market-cap floor."""
    counted = _seed_security(db_session, name="Counted")
    uncounted = _seed_security(db_session, name="Uncounted")
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 3, 1)
    for security in (counted, uncounted):
        _seed_bars(
            storage,
            security_id=security.security_id,
            ticker=security.name[:6].upper(),
            bars=[(as_of - timedelta(days=900 - i), 100.0, 1_000_000) for i in range(900)],
        )
    _seed_shares_fact(
        db_session,
        security_id=counted.security_id,
        period_end=date(2023, 12, 31),
        filing_date=date(2024, 2, 1),
        shares=5e9,
    )
    config = UniverseConfig()

    scope = price_scope(db_session, config, start=as_of)

    assert scope == PriceScope(2022, frozenset({counted.security_id}))
    for prices in (storage, PriceHistory(tmp_path / "parquet", scope)):
        reader = UniverseDataReaderPrefetched(db_session, prices)
        members = UniverseBuilder(config=config, data=reader).get_universe(as_of)
        assert members == {counted.security_id}


def test_without_a_market_cap_floor_every_security_is_in_scope(db_session: Session) -> None:
    config = UniverseConfig(min_market_cap=0.0)

    assert price_scope(db_session, config, start=date(2024, 3, 1)) == PriceScope(2022, None)
