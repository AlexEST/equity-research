"""Unit tests for the year-partitioned parquet :class:`PricesStorage`.

Exercises read-empty, single write, idempotent rewrite, multi-year
split, and atomic-write semantics.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import polars as pl

from equity_research.data.ingestion.eodhd.storage import (
    PRICES_SCHEMA,
    PrefetchedPricesStorage,
    PriceHistory,
    PriceScope,
    PricesStorage,
)


def _bars(security_id: int, ticker: str, dates: list[date], close: float) -> pl.DataFrame:
    n = len(dates)
    return pl.DataFrame(
        {
            "security_id": [security_id] * n,
            "ticker": [ticker] * n,
            "date": dates,
            "open": [close] * n,
            "high": [close] * n,
            "low": [close] * n,
            "close": [close] * n,
            "volume": [1000] * n,
            "adjusted_close": [close] * n,
        },
        schema=PRICES_SCHEMA,
    )


def test_read_year_returns_empty_frame_when_missing(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    out = storage.read_year(2024)
    assert out.height == 0
    assert out.schema == PRICES_SCHEMA


def test_upsert_security_year_writes_and_reads_back(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    frame = _bars(1, "AAPL", [date(2024, 1, 2), date(2024, 1, 3)], 100.0)
    storage.upsert_security_year(2024, security_id=1, frame=frame)

    read_back = storage.read_year(2024)
    assert read_back.height == 2
    assert read_back["ticker"].to_list() == ["AAPL", "AAPL"]


def test_upsert_security_year_replaces_only_that_security(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    msft = _bars(2, "MSFT", [date(2024, 1, 2)], 350.0)
    aapl = _bars(1, "AAPL", [date(2024, 1, 2)], 100.0)
    storage.upsert_security_year(2024, security_id=2, frame=msft)
    storage.upsert_security_year(2024, security_id=1, frame=aapl)

    read_back = storage.read_year(2024).sort("security_id")
    assert read_back["security_id"].to_list() == [1, 2]

    # Re-upsert AAPL with new closes; MSFT must be untouched.
    aapl_v2 = _bars(1, "AAPL", [date(2024, 1, 2), date(2024, 1, 3)], 105.0)
    storage.upsert_security_year(2024, security_id=1, frame=aapl_v2)

    final = storage.read_year(2024).sort(["security_id", "date"])
    assert final.height == 3
    assert final.filter(pl.col("security_id") == 2)["close"].to_list() == [350.0]
    assert final.filter(pl.col("security_id") == 1)["close"].to_list() == [105.0, 105.0]


def test_upsert_security_splits_by_year(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    frame = _bars(
        1,
        "AAPL",
        [date(2023, 12, 29), date(2024, 1, 2), date(2024, 1, 3)],
        100.0,
    )
    years = list(storage.upsert_security(security_id=1, frame=frame) or ())
    assert years == [2023, 2024]
    assert storage.read_year(2023).height == 1
    assert storage.read_year(2024).height == 2


def test_read_security_concatenates_years(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    storage.upsert_security_year(
        2023, security_id=1, frame=_bars(1, "AAPL", [date(2023, 12, 29)], 100.0)
    )
    storage.upsert_security_year(
        2024,
        security_id=1,
        frame=_bars(1, "AAPL", [date(2024, 1, 2), date(2024, 1, 3)], 105.0),
    )
    history = storage.read_security(1)
    assert history.height == 3
    assert history["date"].to_list() == [date(2023, 12, 29), date(2024, 1, 2), date(2024, 1, 3)]


def test_atomic_write_leaves_no_tmp_files(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    frame = _bars(1, "AAPL", [date(2024, 1, 2)], 100.0)
    storage.upsert_security_year(2024, security_id=1, frame=frame)
    leftover = list((tmp_path / "prices_daily" / "year=2024").glob("*.tmp"))
    assert leftover == []


def test_upsert_empty_frame_is_noop(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path)
    storage.upsert_security_year(2024, security_id=1, frame=pl.DataFrame(schema=PRICES_SCHEMA))
    # No file written.
    assert not (tmp_path / "prices_daily" / "year=2024" / "prices.parquet").exists()


def _store_with_two_securities(root: Path) -> PricesStorage:
    """Security 1 since 2019; security 2 also trades on 2024-01-15, when 1 does not."""
    storage = PricesStorage(root)
    storage.upsert_security(
        1, _bars(1, "AAPL", [date(2019, 5, 2), date(2023, 12, 29), date(2024, 1, 16)], 100.0)
    )
    storage.upsert_security(2, _bars(2, "MSFT", [date(2024, 1, 15), date(2024, 1, 16)], 350.0))
    return storage


def test_panel_holds_only_the_securities_and_years_in_scope(tmp_path: Path) -> None:
    _store_with_two_securities(tmp_path)

    panel = PriceHistory(tmp_path, PriceScope(2023, frozenset({1}))).panel(pl.col("close"))

    assert panel.columns.tolist() == [1]
    assert panel[1].dropna().to_dict() == {
        pd.Timestamp("2023-12-29"): 100.0,
        pd.Timestamp("2024-01-16"): 100.0,
    }


def test_panel_keeps_the_days_on_which_only_other_securities_traded(tmp_path: Path) -> None:
    """Look-back windows count rows, so a missing day would shift them."""
    _store_with_two_securities(tmp_path)

    panel = PriceHistory(tmp_path, PriceScope(2023, frozenset({1}))).panel(pl.col("close"))

    assert panel.index.tolist() == [
        pd.Timestamp("2023-12-29"),
        pd.Timestamp("2024-01-15"),
        pd.Timestamp("2024-01-16"),
    ]


def test_first_bar_dates_look_past_the_first_year_in_scope(tmp_path: Path) -> None:
    _store_with_two_securities(tmp_path)

    history = PriceHistory(tmp_path, PriceScope(2024, frozenset({1})))

    assert history.first_bar_dates() == {1: date(2019, 5, 2)}


def test_an_empty_store_has_no_panel_and_no_first_bars(tmp_path: Path) -> None:
    history = PriceHistory(tmp_path)

    assert history.panel(pl.col("close")).empty
    assert history.first_bar_dates() == {}


def test_prefetched_bars_are_the_stored_ones_within_the_scope(tmp_path: Path) -> None:
    storage = _store_with_two_securities(tmp_path)

    prefetched = PrefetchedPricesStorage(PriceHistory(tmp_path, PriceScope(2023, frozenset({1}))))

    since_2023 = storage.read_security(1).filter(pl.col("date") >= date(2023, 1, 1))
    assert prefetched.read_security(1).equals(since_2023)
    assert prefetched.read_security(2).is_empty()
