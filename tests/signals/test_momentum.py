"""Tests for the 12-1 momentum signal."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import polars as pl

from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage
from equity_research.signals.momentum import Momentum12_1


def _seed(
    storage: PricesStorage,
    *,
    security_id: int,
    bars: list[tuple[date, float]],
) -> None:
    if not bars:
        return
    frame = pl.DataFrame(
        {
            "security_id": [security_id] * len(bars),
            "ticker": [f"S{security_id}"] * len(bars),
            "date": [b[0] for b in bars],
            "open": [b[1] for b in bars],
            "high": [b[1] for b in bars],
            "low": [b[1] for b in bars],
            "close": [b[1] for b in bars],
            "volume": [1_000_000] * len(bars),
            "adjusted_close": [b[1] for b in bars],
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def test_momentum_picks_up_known_price_path(tmp_path: Path) -> None:
    """Linear price growth: stock 1 doubles over the lookback;
    stock 2 grows 50%. Score for 1 must exceed score for 2."""
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    bars_1 = [
        (as_of - timedelta(days=400), 50.0),  # base, 13m ago
        (as_of - timedelta(days=400 - 365 + 1), 50.0),  # near base cutoff
        (as_of - timedelta(days=30), 100.0),  # recent (skipped month)
        (as_of, 110.0),  # current
    ]
    bars_2 = [
        (as_of - timedelta(days=400), 100.0),
        (as_of - timedelta(days=400 - 365 + 1), 100.0),
        (as_of - timedelta(days=30), 150.0),
        (as_of, 160.0),
    ]
    _seed(storage, security_id=1, bars=bars_1)
    _seed(storage, security_id=2, bars=bars_2)

    signal = Momentum12_1(storage=storage)
    scores = signal(as_of, {1, 2})

    # Stock 1: recent 100 / base 50 - 1 = 1.0 (100% return)
    # Stock 2: recent 150 / base 100 - 1 = 0.5 (50% return)
    assert scores[1] > scores[2]
    assert scores[1] > 0.0
    assert scores[2] > 0.0


def test_momentum_drops_securities_without_history(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    # Only one bar — too recent to provide a 12m base.
    _seed(storage, security_id=1, bars=[(date(2024, 6, 1), 100.0)])
    # No bars at all for 2.

    signal = Momentum12_1(storage=storage)
    scores = signal(as_of, {1, 2})
    assert scores.empty


def test_momentum_skip_window_means_recent_bar_is_one_month_old(tmp_path: Path) -> None:
    """A bar in the skipped month must NOT be used as 'recent_close'."""
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    bars = [
        (as_of - timedelta(days=400), 50.0),
        (as_of - timedelta(days=30), 100.0),  # boundary: recent close
        (as_of - timedelta(days=10), 200.0),  # inside the skip month — must be ignored
        (as_of, 250.0),
    ]
    _seed(storage, security_id=1, bars=bars)
    signal = Momentum12_1(storage=storage)
    scores = signal(as_of, {1})
    # Should be 100 / 50 - 1 = 1.0, NOT 200/50 - 1 = 3.0 nor 250/50 - 1 = 4.0.
    assert scores[1] == 1.0


def test_momentum_empty_universe_returns_empty_series(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")
    signal = Momentum12_1(storage=storage)
    scores = signal(date(2024, 6, 30), set())
    assert scores.empty
    assert scores.dtype == "float64"


def test_momentum_returns_security_id_indexed_series(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    _seed(
        storage,
        security_id=42,
        bars=[
            (as_of - timedelta(days=400), 50.0),
            (as_of - timedelta(days=30), 100.0),
        ],
    )
    signal = Momentum12_1(storage=storage)
    scores = signal(as_of, {42})
    assert isinstance(scores, pd.Series)
    assert scores.index.name == "security_id"
    assert 42 in scores.index
