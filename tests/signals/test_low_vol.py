"""Tests for the 252-day low-volatility signal.

Three invariants we want to seal:

1. The signal ranks **lower-volatility names higher** (the negation
   convention that lets the same top-decile constructor pick "the
   best" without sign-awareness).
2. Splits/dividends do not pollute the volatility number — the panel
   builds on ``adjusted_close``, not raw close.
3. Securities with insufficient history (less than the configured
   minimum) are dropped, not assigned a partial / zero score.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from equity_research.data.ingestion.eodhd.storage import (
    PRICES_SCHEMA,
    PriceHistory,
    PriceScope,
    PricesStorage,
)
from equity_research.signals.low_vol import LowVol252, LowVol252Prefetched
from equity_research.signals.momentum import Momentum12_1Prefetched


def _seed(
    storage: PricesStorage,
    *,
    security_id: int,
    bars: list[tuple[date, float]],
    adjusted_closes: list[float] | None = None,
) -> None:
    if not bars:
        return
    if adjusted_closes is None:
        adjusted_closes = [b[1] for b in bars]
    if len(adjusted_closes) != len(bars):
        raise ValueError("adjusted_closes length must match bars length")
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
            "adjusted_close": adjusted_closes,
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def _gaussian_walk(
    *, as_of: date, sigma: float, n_days: int = 400, seed: int = 0
) -> tuple[list[tuple[date, float]], list[float]]:
    """Geometric Brownian motion with a known daily-return sigma.

    Returns (bars, adjusted_closes) sized to ``n_days`` business days
    ending at ``as_of - 1``. The synthetic path lets us assert that
    the signal recovers the seeded sigma directly.
    """
    rng = np.random.default_rng(seed)
    returns = rng.normal(loc=0.0, scale=sigma, size=n_days)
    prices = 100.0 * np.cumprod(1.0 + returns)
    bars = [
        (as_of - timedelta(days=n_days - i), float(p))
        for i, p in enumerate(prices)
    ]
    return bars, [b[1] for b in bars]


def test_signal_ranks_lower_vol_higher(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    # Stock 1: low vol (1% daily sigma); stock 2: high vol (3%).
    bars_low, adj_low = _gaussian_walk(as_of=as_of, sigma=0.01, seed=1)
    bars_high, adj_high = _gaussian_walk(as_of=as_of, sigma=0.03, seed=2)
    _seed(storage, security_id=1, bars=bars_low, adjusted_closes=adj_low)
    _seed(storage, security_id=2, bars=bars_high, adjusted_closes=adj_high)

    signal = LowVol252(storage=storage)
    scores = signal(as_of, universe={1, 2})

    assert set(scores.index) == {1, 2}
    # Negation: lower-vol stock has the higher (less-negative) score.
    assert scores[1] > scores[2]
    # And the magnitude is roughly 3x apart (sigma 0.01 vs 0.03).
    assert -scores[2] / -scores[1] > 2.0


def test_signal_ignores_raw_close_splits(tmp_path: Path) -> None:
    """A raw-close split discontinuity should NOT show up in the
    volatility number, because the panel reads ``adjusted_close``."""
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)

    # Flat adjusted_close (zero vol economically), but raw close has a
    # 2:1 split halfway through (huge jump).
    n_days = 300
    bars: list[tuple[date, float]] = []
    adj: list[float] = []
    for i in range(n_days):
        d = as_of - timedelta(days=n_days - i)
        # Pre-split: $200 raw, $100 adjusted; post-split: $100 raw, $100 adjusted.
        raw = 200.0 if i < n_days // 2 else 100.0
        bars.append((d, raw))
        adj.append(100.0)
    _seed(storage, security_id=1, bars=bars, adjusted_closes=adj)

    signal = LowVol252(storage=storage)
    scores = signal(as_of, universe={1})

    # Zero-vol on adjusted_close → defensive drop kicks in (we filter
    # out exact-zero results to avoid degenerate ranking).
    assert 1 not in scores.index


def test_signal_drops_insufficient_history(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    # Only 50 bars — well below the 200-required minimum.
    bars = [(as_of - timedelta(days=50 - i), 100.0 + i) for i in range(50)]
    _seed(storage, security_id=1, bars=bars)

    signal = LowVol252(storage=storage)
    scores = signal(as_of, universe={1})

    assert scores.empty


def test_prefetched_matches_per_security_implementation(tmp_path: Path) -> None:
    """The vectorised prefetched signal must produce the same ranking
    as the per-security reader on the same data — the two share a
    convention and we want to detect drift between them."""
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    bars_a, adj_a = _gaussian_walk(as_of=as_of, sigma=0.012, seed=3)
    bars_b, adj_b = _gaussian_walk(as_of=as_of, sigma=0.024, seed=4)
    bars_c, adj_c = _gaussian_walk(as_of=as_of, sigma=0.018, seed=5)
    _seed(storage, security_id=1, bars=bars_a, adjusted_closes=adj_a)
    _seed(storage, security_id=2, bars=bars_b, adjusted_closes=adj_b)
    _seed(storage, security_id=3, bars=bars_c, adjusted_closes=adj_c)

    per_security = LowVol252(storage=storage)(as_of, universe={1, 2, 3})
    prefetched = LowVol252Prefetched(storage=storage)(as_of, universe={1, 2, 3})

    # Both must rank the three securities identically.
    assert per_security.sort_values().index.to_list() == prefetched.sort_values().index.to_list()


def test_leaving_out_other_securities_and_old_years_changes_no_score(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    bars, _ = _gaussian_walk(as_of=as_of, sigma=0.01, n_days=900, seed=3)
    holiday = as_of - timedelta(days=100)
    _seed(storage, security_id=1, bars=[bar for bar in bars if bar[0] != holiday])
    _seed(storage, security_id=2, bars=bars)

    narrowed = PriceHistory(tmp_path / "parquet", PriceScope(2022, frozenset({1})))

    for signal in (LowVol252Prefetched, Momentum12_1Prefetched):
        pd.testing.assert_series_equal(
            signal(storage=narrowed)(as_of, {1}), signal(storage=storage)(as_of, {1})
        )


def test_a_day_without_a_bar_loses_no_return(tmp_path: Path) -> None:
    """On US holidays the files hold bars of a few other securities only."""
    storage = PricesStorage(tmp_path / "parquet")
    as_of = date(2024, 6, 30)
    # Fewer bars than the window, so both signals use every return there is.
    bars, _ = _gaussian_walk(as_of=as_of, sigma=0.01, n_days=240, seed=3)
    holiday = as_of - timedelta(days=100)
    _seed(storage, security_id=1, bars=[bar for bar in bars if bar[0] != holiday])
    _seed(storage, security_id=2, bars=bars)

    from_own_bars = LowVol252(storage=storage)(as_of, {1, 2})
    prefetched = LowVol252Prefetched(storage=storage)(as_of, {1, 2})

    pd.testing.assert_series_equal(prefetched.sort_index(), from_own_bars.sort_index())
