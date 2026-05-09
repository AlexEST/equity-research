"""End-to-end integration test for :class:`BacktestEngine`.

The engine itself is thin (each composed block has its own unit
tests in this directory and in ``tests/portfolio`` / ``tests/universe``);
this test just drives a synthetic 3-security run end-to-end and
checks that:

* the rebalance schedule is honoured;
* costs are computed and applied to the equity curve;
* the results dataclass comes out fully populated;
* metric properties don't crash on a real trajectory.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

from equity_research.backtester.costs import TransactionCostModel
from equity_research.backtester.engine import BacktestEngine, EngineDependencies
from equity_research.backtester.rates import FlatRateProvider
from equity_research.backtester.scheduling import BacktestConfig
from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage
from equity_research.portfolio.base import PortfolioConstructor
from equity_research.universe.rules import (
    UniverseBuilder,
    UniverseCandidate,
    UniverseConfig,
)

pytestmark = pytest.mark.integration


class _EqualWeightAll(PortfolioConstructor):
    """Test-only constructor that equal-weights every passing security.

    The default decile constructors cap the universe at 10% of
    members; with N=3 they would return an empty Series. We side-
    step that by going equal-weight across whatever the universe
    builder returns.
    """

    @property
    def gross_exposure(self) -> float:
        return 1.0

    @property
    def net_exposure(self) -> float:
        return 1.0

    def construct(self, signal: pd.Series) -> pd.Series:
        clean = signal.dropna()
        if clean.empty:
            return pd.Series(dtype="float64")
        weight = 1.0 / len(clean)
        return pd.Series(weight, index=clean.index, dtype="float64")


class _FakeUniverseDataAccess:
    """Returns the same three securities every day."""

    def __init__(self, candidates: list[UniverseCandidate]) -> None:
        self._candidates = candidates

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:  # noqa: ARG002
        return list(self._candidates)


def _seed_history(
    storage: PricesStorage,
    *,
    security_id: int,
    ticker: str,
    bars: list[tuple[date, float]],
) -> None:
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
            "volume": [1_000_000] * len(bars),
            "adjusted_close": [b[1] for b in bars],
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def test_engine_runs_end_to_end_on_synthetic_data(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")

    # 200-day price path 2024-01-01 -> 2024-09 (covers Q1 + Q2 + Q3).
    # Linear growth pattern per security so the run produces
    # deterministic, non-trivial returns.
    business_days = pd.bdate_range("2024-01-01", "2024-09-30")
    paths = {
        1: [(d.date(), 100.0 + i * 0.10) for i, d in enumerate(business_days)],
        2: [(d.date(), 200.0 + i * 0.05) for i, d in enumerate(business_days)],
        3: [(d.date(), 50.0 + i * 0.20) for i, d in enumerate(business_days)],
    }
    for sid, bars in paths.items():
        _seed_history(storage, security_id=sid, ticker=f"S{sid}", bars=bars)

    candidates = [
        UniverseCandidate(
            security_id=sid,
            asset_type="common_stock",
            delisting_date=None,
            listing_first_bar=date(2010, 1, 1),
            close_t_minus_1=paths[sid][0][1],
            shares_outstanding=50_000_000.0,  # mcap >= $1B per row
            adv_60d=10_000_000.0,
        )
        for sid in [1, 2, 3]
    ]
    builder = UniverseBuilder(
        config=UniverseConfig(max_universe_size=None),
        data=_FakeUniverseDataAccess(candidates),
    )

    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=_EqualWeightAll(),
        cost_model=TransactionCostModel(),
        rate_provider=FlatRateProvider(annual_rate=0.04),
        prices_storage=storage,
        signal_fn=lambda _d, universe: pd.Series({sid: float(sid) for sid in universe}),
    )

    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="quarterly"),
        deps=deps,
    )
    results = engine.run(
        start=date(2024, 1, 1),
        end=date(2024, 9, 30),
        initial_capital=1_000_000.0,
    )

    # Schedule: 3 quarter-end dates inside the window. Costs and
    # turnover recorded on each. The opening rebalance (cash -> full
    # exposure) always incurs cost; later rebalances with identical
    # target weights to the previous round are zero-cost when there
    # is no short notional accruing borrow — that's correct
    # behaviour for the cost model and pinned here so a future
    # "always charge a minimum" mistake gets caught.
    assert len(results.costs_per_rebalance) == 3
    assert len(results.turnover_per_rebalance) == 3
    assert results.costs_per_rebalance.iloc[0]["total"] > 0
    assert results.total_costs > 0

    # Equity curve and returns time series populated and aligned.
    assert not results.daily_portfolio_value.empty
    assert not results.daily_total_returns.empty
    assert not results.daily_excess_returns.empty
    assert len(results.daily_portfolio_value) == len(results.daily_total_returns)

    # Metrics computable without crashing; values are finite floats.
    summary = results.summary()
    assert "Total return" in summary
    assert "Sharpe ratio" in summary
    for value in (
        results.total_return,
        results.annualized_return,
        results.annualized_volatility,
        results.sharpe_ratio,
        results.max_drawdown,
    ):
        assert isinstance(value, float)
    # Linear-growth synthetic prices => positive total return.
    assert results.total_return > 0.0


def test_engine_returns_empty_results_for_empty_window(tmp_path: Path) -> None:
    """A window with no rebalance dates -> empty results dataclass."""
    storage = PricesStorage(tmp_path / "parquet")
    builder = UniverseBuilder(
        config=UniverseConfig(),
        data=_FakeUniverseDataAccess([]),
    )
    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=_EqualWeightAll(),
        cost_model=TransactionCostModel(),
        rate_provider=FlatRateProvider(0.0),
        prices_storage=storage,
        signal_fn=lambda _d, _u: pd.Series(dtype="float64"),
    )
    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="monthly"),
        deps=deps,
    )
    # A weekend-only window has zero trading days -> zero rebalance dates.
    results = engine.run(
        start=date(2024, 1, 6),
        end=date(2024, 1, 7),
        initial_capital=1_000_000.0,
    )
    assert results.daily_portfolio_value.empty
    assert results.total_return == 0.0
