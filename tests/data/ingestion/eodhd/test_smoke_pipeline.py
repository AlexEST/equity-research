"""End-to-end EODHD pipeline smoke test.

Drives universe → per-ticker prices → bulk-with-CA-in-gap on a
synthetic FB→META rebrand around a 4-for-1 split, asserting the
four invariants the audit's priority fixes targeted:

1. C1 — active securities stay active across rebrands.
2. C3 — PIT ticker `valid_from` is refined to the first observed bar.
3. C2 — bulk loader re-pulls per-ticker history when a known CA falls
   in the gap between the previously persisted bar and the bulk bar,
   and does NOT re-pull when there is no such CA.

The retroactive-vendor-adjustment scenario is simulated with two
distinct ``/eod`` responses: the first (during the per-ticker pull)
predates the split and reports ``adjusted_close == close``; the
second (during the bulk-triggered re-pull, ``force_refresh=True``)
returns the same dates with ``adjusted_close`` retroactively
split-adjusted.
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
from equity_research.data.ingestion.eodhd import (
    EodhdClient,
    PricesStorage,
    ingest_bulk_day,
    ingest_prices_for_ticker,
)
from equity_research.data.ingestion.eodhd.universe import load_universe
from equity_research.data.storage.models import (
    CorporateAction,
    CorporateActionType,
    Security,
    SecurityTicker,
)

pytestmark = pytest.mark.integration

SHARED_ISIN = "US30303M1027"
AS_OF = date(2024, 6, 12)
SPLIT_DATE = date(2024, 6, 10)
PRE_SPLIT_BARS = (date(2024, 6, 7), date(2024, 6, 8))


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        eodhd_api_key="fake-key",
        eodhd_base_url="https://eodhd.com/api",
        eodhd_rate_limit_per_second=1000.0,
        eodhd_cache_dir=tmp_path / "cache",
        parquet_dir=tmp_path / "parquet",
    )


def _universe_active() -> list[dict[str, object]]:
    return [
        {
            "Code": "META",
            "Name": "Meta Platforms Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": SHARED_ISIN,
        },
    ]


def _universe_delisted() -> list[dict[str, object]]:
    return [
        {
            "Code": "FB",
            "Name": "Facebook Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": SHARED_ISIN,
        },
    ]


def _eod_pre_split() -> list[dict[str, object]]:
    """Vendor view *before* the 2024-06-10 split is announced.
    ``adjusted_close == close`` because no future event yet exists."""
    return [
        {
            "date": "2024-06-07",
            "open": 500.0,
            "high": 502.0,
            "low": 498.0,
            "close": 500.0,
            "adjusted_close": 500.0,
            "volume": 1000,
        },
        {
            "date": "2024-06-08",
            "open": 500.0,
            "high": 502.0,
            "low": 498.0,
            "close": 500.0,
            "adjusted_close": 500.0,
            "volume": 1000,
        },
    ]


def _eod_post_split() -> list[dict[str, object]]:
    """Vendor view *after* the split. Older bars retroactively split-adjusted
    (``adjusted_close = close / 4``); 2024-06-10 carries the post-split close."""
    return [
        {
            "date": "2024-06-07",
            "open": 500.0,
            "high": 502.0,
            "low": 498.0,
            "close": 500.0,
            "adjusted_close": 125.0,
            "volume": 1000,
        },
        {
            "date": "2024-06-08",
            "open": 500.0,
            "high": 502.0,
            "low": 498.0,
            "close": 500.0,
            "adjusted_close": 125.0,
            "volume": 1000,
        },
        {
            "date": "2024-06-10",
            "open": 125.0,
            "high": 127.0,
            "low": 124.0,
            "close": 125.0,
            "adjusted_close": 125.0,
            "volume": 4000,
        },
    ]


def _splits_payload() -> list[dict[str, str]]:
    return [{"date": SPLIT_DATE.isoformat(), "split": "4.000000/1.000000"}]


def _bulk_split_day() -> list[dict[str, object]]:
    return [
        {
            "code": "META",
            "exchange_short_name": "US",
            "date": SPLIT_DATE.isoformat(),
            "open": 125.0,
            "high": 127.0,
            "low": 124.0,
            "close": 125.0,
            "adjusted_close": 125.0,
            "volume": 4000,
        },
    ]


def _bulk_day_after_split() -> list[dict[str, object]]:
    return [
        {
            "code": "META",
            "exchange_short_name": "US",
            "date": "2024-06-11",
            "open": 130.0,
            "high": 132.0,
            "low": 128.0,
            "close": 130.0,
            "adjusted_close": 130.0,
            "volume": 5000,
        },
    ]


def test_pipeline_seals_rebrand_repull_and_pit_invariants(
    db_session: Session,
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    storage = PricesStorage(settings.parquet_dir)

    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/exchange-symbol-list/US").mock(
            side_effect=[
                httpx.Response(200, json=_universe_active()),
                httpx.Response(200, json=_universe_delisted()),
            ]
        )
        mock.get("/eod/META.US").mock(
            side_effect=[
                httpx.Response(200, json=_eod_pre_split()),
                httpx.Response(200, json=_eod_post_split()),
            ]
        )
        mock.get("/splits/META.US").mock(
            return_value=httpx.Response(200, json=_splits_payload())
        )
        mock.get("/div/META.US").mock(return_value=httpx.Response(200, json=[]))
        mock.get("/eod-bulk-last-day/US").mock(
            side_effect=[
                httpx.Response(200, json=_bulk_split_day()),
                httpx.Response(200, json=_bulk_day_after_split()),
            ]
        )

        with EodhdClient(settings) as client:
            # ----- Phase 1: universe loader handles FB→META rebrand (C1).
            universe_stats = load_universe(
                db_session, client=client, exchange_group="US", as_of=AS_OF
            )
            db_session.flush()

            meta = db_session.scalars(
                sa.select(Security).where(Security.isin == SHARED_ISIN)
            ).one()
            assert meta.delisting_date is None
            assert universe_stats.delistings_recorded == 0
            assert universe_stats.ticker_changes_recorded == 1

            # ----- Phase 2: prices loader writes pre-split history and
            # refines META's open ticker valid_from to first /eod bar (C3).
            prices_stats = ingest_prices_for_ticker(
                db_session,
                client=client,
                storage=storage,
                ticker="META",
                exchange_group="US",
                primary_exchange="NASDAQ",
            )
            assert prices_stats.bars == len(PRE_SPLIT_BARS)
            assert prices_stats.ca.splits_inserted == 1
            assert prices_stats.ticker_window_refined is True

            meta_open = db_session.scalars(
                sa.select(SecurityTicker)
                .where(SecurityTicker.security_id == meta.security_id)
                .where(SecurityTicker.ticker == "META")
                .where(SecurityTicker.valid_to.is_(None))
            ).one()
            assert meta_open.valid_from == PRE_SPLIT_BARS[0]

            history = storage.read_security(meta.security_id).sort("date")
            assert history["date"].to_list() == list(PRE_SPLIT_BARS)
            assert history["adjusted_close"].to_list() == [500.0, 500.0]

            # ----- Phase 3: bulk on the split day. CA at 2024-06-10 falls
            # in the gap (2024-06-08, 2024-06-10] → re-pull is triggered
            # and the parquet is rewritten with vendor's retroactively
            # split-adjusted history (C2).
            split_day_stats = ingest_bulk_day(
                db_session,
                client=client,
                storage=storage,
                exchange_group="US",
                bulk_date=SPLIT_DATE,
                report_dir=tmp_path / "reports",
            )
            assert len(split_day_stats.repull_events) == 1
            event = split_day_stats.repull_events[0]
            assert event.ticker == "META"
            assert event.ca_action_type == CorporateActionType.stock_split.value
            assert event.ca_effective_date == SPLIT_DATE

            history = storage.read_security(meta.security_id).sort("date")
            by_date = {row["date"]: row for row in history.iter_rows(named=True)}
            # Pre-split bars: close stays at 500, adj is now retroactively 125.
            for bar_date in PRE_SPLIT_BARS:
                assert by_date[bar_date]["close"] == 500.0
                assert by_date[bar_date]["adjusted_close"] == 125.0
            # Split day: 1:1 vendor adjustment post-split.
            assert by_date[SPLIT_DATE]["close"] == 125.0
            assert by_date[SPLIT_DATE]["adjusted_close"] == 125.0

            # Re-pull audit CSV is stamped with the bulk day, not wall-clock.
            csv_files = list((tmp_path / "reports").glob("repull_*.csv"))
            assert [p.name for p in csv_files] == [f"repull_{SPLIT_DATE.isoformat()}.csv"]

            # ----- Phase 4: bulk on the day after the split. The split CA
            # falls outside the gap (2024-06-10, 2024-06-11], so no re-pull
            # fires — the bulk loader is not noisy on normal post-CA days.
            next_day_stats = ingest_bulk_day(
                db_session,
                client=client,
                storage=storage,
                exchange_group="US",
                bulk_date=date(2024, 6, 11),
                report_dir=tmp_path / "reports",
            )
            assert next_day_stats.repull_events == []

    # Final invariants
    actions = db_session.scalars(
        sa.select(CorporateAction)
        .where(CorporateAction.security_id == meta.security_id)
        .order_by(CorporateAction.effective_date)
    ).all()
    action_kinds = {(a.action_type, a.effective_date) for a in actions}
    assert (CorporateActionType.stock_split.value, SPLIT_DATE) in action_kinds
    assert (CorporateActionType.ticker_change.value, AS_OF) in action_kinds
