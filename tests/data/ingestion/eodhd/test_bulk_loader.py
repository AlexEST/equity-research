"""DB+parquet integration test for the bulk daily updater.

The bulk loader now re-pulls per-ticker history whenever a known CA
falls in the gap between the previously persisted bar and the bulk
bar (rather than checking the adjusted/raw price ratio, which had a
false negative on the exact split scenario it claimed to catch).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import polars as pl
import pytest
import respx
from sqlalchemy.orm import Session

from equity_research.config import Settings
from equity_research.data.ingestion.eodhd import (
    PRICES_SCHEMA,
    EodhdClient,
    PricesStorage,
    ingest_bulk_day,
)
from equity_research.data.storage.models import (
    CorporateAction,
    CorporateActionType,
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


def _seed_security(
    session: Session,
    *,
    ticker: str,
    exchange: str = "NASDAQ",
) -> Security:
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


def _seed_yesterday_bar(
    storage: PricesStorage,
    *,
    security_id: int,
    ticker: str,
    bar_date: date,
    close: float,
    adjusted_close: float,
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
            "adjusted_close": [adjusted_close],
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def _bulk_response(rows: list[dict[str, object]]) -> httpx.Response:
    return httpx.Response(200, json=rows)


def test_bulk_appends_matched_and_skips_unknown(
    db_session: Session,
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    aapl = _seed_security(db_session, ticker="AAPL", exchange="NASDAQ")

    storage = PricesStorage(settings.parquet_dir)
    payload = [
        {
            "code": "AAPL",
            "exchange_short_name": "US",
            "date": "2026-05-09",
            "open": 250.0,
            "high": 252.0,
            "low": 249.0,
            "close": 251.0,
            "adjusted_close": 251.0,
            "volume": 30000000,
        },
        {
            "code": "UNKNOWN_TICKER",
            "exchange_short_name": "US",
            "date": "2026-05-09",
            "open": 1.0,
            "high": 1.0,
            "low": 1.0,
            "close": 1.0,
            "adjusted_close": 1.0,
            "volume": 0,
        },
    ]
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/eod-bulk-last-day/US").mock(return_value=_bulk_response(payload))
        with EodhdClient(settings) as client:
            stats = ingest_bulk_day(
                db_session,
                client=client,
                storage=storage,
                exchange_group="US",
            )

    assert stats.fetched_rows == 2
    assert stats.matched_rows == 1
    assert stats.rows_skipped_no_ticker == 1
    assert stats.securities_updated == 1
    assert stats.repull_events == []

    history = storage.read_security(aapl.security_id)
    assert history.height == 1
    assert history["close"].to_list() == [251.0]


def test_bulk_retroactive_split_triggers_repull(
    db_session: Session,
    tmp_path: Path,
) -> None:
    """A stock_split CA recorded for the bulk day means the vendor has
    re-adjusted older bars in their database. Our parquet still holds
    the pre-split ``adjusted_close`` for yesterday — re-pull /eod for
    that ticker so the persisted history matches the vendor."""
    settings = _settings(tmp_path)
    aapl = _seed_security(db_session, ticker="AAPL", exchange="NASDAQ")

    db_session.add(
        CorporateAction(
            security_id=aapl.security_id,
            action_type=CorporateActionType.stock_split.value,
            effective_date=date(2026, 5, 9),
            knowable_date=date(2026, 5, 9),
            payload={"ratio_to": 4.0, "ratio_from": 1.0},
            source="eodhd",
        )
    )
    db_session.flush()

    storage = PricesStorage(settings.parquet_dir)
    _seed_yesterday_bar(
        storage,
        security_id=aapl.security_id,
        ticker="AAPL",
        bar_date=date(2026, 5, 8),
        close=500.0,
        adjusted_close=500.0,
    )

    bulk_payload = [
        {
            "code": "AAPL",
            "exchange_short_name": "US",
            "date": "2026-05-09",
            "open": 125.0,
            "high": 127.0,
            "low": 124.0,
            "close": 125.0,
            "adjusted_close": 125.0,
            "volume": 30000000,
        },
    ]
    # Vendor's authoritative /eod after re-adjustment: yesterday's
    # adjusted_close has been pulled to 125, today's stays at 125.
    eod_payload = [
        {
            "date": "2026-05-08",
            "open": 500.0,
            "high": 510.0,
            "low": 495.0,
            "close": 500.0,
            "adjusted_close": 125.0,
            "volume": 1000,
        },
        {
            "date": "2026-05-09",
            "open": 125.0,
            "high": 127.0,
            "low": 124.0,
            "close": 125.0,
            "adjusted_close": 125.0,
            "volume": 30000000,
        },
    ]
    splits_payload = [{"date": "2026-05-09", "split": "4.000000/1.000000"}]

    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/eod-bulk-last-day/US").mock(return_value=_bulk_response(bulk_payload))
        mock.get("/eod/AAPL.US").mock(return_value=httpx.Response(200, json=eod_payload))
        mock.get("/splits/AAPL.US").mock(return_value=httpx.Response(200, json=splits_payload))
        mock.get("/div/AAPL.US").mock(return_value=httpx.Response(200, json=[]))
        with EodhdClient(settings) as client:
            stats = ingest_bulk_day(
                db_session,
                client=client,
                storage=storage,
                exchange_group="US",
                report_dir=tmp_path / "reports",
            )

    assert len(stats.repull_events) == 1
    event = stats.repull_events[0]
    assert event.ticker == "AAPL"
    assert event.bar_date == date(2026, 5, 9)
    assert event.ca_action_type == CorporateActionType.stock_split.value
    assert event.ca_effective_date == date(2026, 5, 9)
    assert event.bars_after_repull == 2

    # Yesterday's adjusted_close is now the vendor's re-adjusted value.
    history = storage.read_security(aapl.security_id).sort("date")
    assert history.height == 2
    yesterday = history.filter(pl.col("date") == date(2026, 5, 8))
    assert yesterday["close"].to_list() == [500.0]
    assert yesterday["adjusted_close"].to_list() == [125.0]

    # Audit CSV is written stamped with the bulk day.
    csv_files = list((tmp_path / "reports").glob("repull_*.csv"))
    assert len(csv_files) == 1
    assert csv_files[0].name == "repull_2026-05-09.csv"


def test_bulk_normal_day_does_not_repull(
    db_session: Session,
    tmp_path: Path,
) -> None:
    """No CA in the gap → no re-pull is triggered, even if the prior
    bar had a non-trivial adj/close ratio."""
    settings = _settings(tmp_path)
    aapl = _seed_security(db_session, ticker="AAPL", exchange="NASDAQ")

    storage = PricesStorage(settings.parquet_dir)
    _seed_yesterday_bar(
        storage,
        security_id=aapl.security_id,
        ticker="AAPL",
        bar_date=date(2026, 5, 8),
        close=250.0,
        adjusted_close=240.0,
    )

    bulk_payload = [
        {
            "code": "AAPL",
            "exchange_short_name": "US",
            "date": "2026-05-09",
            "open": 251.0,
            "high": 253.0,
            "low": 250.0,
            "close": 252.0,
            "adjusted_close": 252.0,
            "volume": 30000000,
        },
    ]
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/eod-bulk-last-day/US").mock(return_value=_bulk_response(bulk_payload))
        with EodhdClient(settings) as client:
            stats = ingest_bulk_day(
                db_session,
                client=client,
                storage=storage,
                exchange_group="US",
            )

    assert stats.repull_events == []
    history = storage.read_security(aapl.security_id).sort("date")
    assert history.height == 2


def test_bulk_only_targets_active_security_tickers(
    db_session: Session,
    tmp_path: Path,
) -> None:
    """A security whose ticker interval is closed must not receive a row."""
    settings = _settings(tmp_path)
    sec = Security(
        name="Old Co",
        asset_type="common_stock",
        primary_exchange="NASDAQ",
    )
    db_session.add(sec)
    db_session.flush()
    db_session.add(
        SecurityTicker(
            security_id=sec.security_id,
            ticker="OLDCO",
            valid_from=date(2010, 1, 1),
            valid_to=date(2020, 6, 1),
        )
    )
    db_session.flush()

    storage = PricesStorage(settings.parquet_dir)
    payload = [
        {
            "code": "OLDCO",
            "exchange_short_name": "US",
            "date": "2026-05-09",
            "open": 1.0,
            "high": 1.0,
            "low": 1.0,
            "close": 1.0,
            "adjusted_close": 1.0,
            "volume": 0,
        },
    ]
    with respx.mock(base_url=settings.eodhd_base_url) as mock:
        mock.get("/eod-bulk-last-day/US").mock(return_value=_bulk_response(payload))
        with EodhdClient(settings) as client:
            stats = ingest_bulk_day(
                db_session,
                client=client,
                storage=storage,
                exchange_group="US",
            )

    assert stats.matched_rows == 0
    assert storage.read_security(sec.security_id).is_empty()
