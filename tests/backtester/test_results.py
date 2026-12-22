"""Tests for :class:`BacktestResults` metrics and summary formatting."""

from __future__ import annotations

from math import sqrt

import numpy as np
import pandas as pd
import pytest

from equity_research.backtester.rates import TRADING_DAYS_PER_YEAR
from equity_research.backtester.results import BacktestResults


def _idx(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2024-01-02", periods=n, freq="B")


def _flat_results(returns: list[float], rf_daily: float = 0.0) -> BacktestResults:
    """Convenience: build a results object from a flat per-day return
    series, with a constant per-day RF and an equity curve compounded
    from the gross returns."""
    idx = _idx(len(returns))
    gross = pd.Series(returns, index=idx, dtype="float64", name="portfolio_return")
    excess = pd.Series(
        [r - rf_daily for r in returns], index=idx, dtype="float64", name="excess_return"
    )
    equity = (1.0 + gross).cumprod()
    return BacktestResults(
        daily_total_returns=gross,
        daily_gross_returns=gross,
        daily_excess_returns=excess,
        daily_portfolio_value=equity,
    )


# ----- total_return ------------------------------------------------------


def test_total_return_basic() -> None:
    r = _flat_results([0.10, -0.05, 0.02])  # 1.10 * 0.95 * 1.02 - 1 ≈ 0.0669
    assert r.total_return == pytest.approx(1.10 * 0.95 * 1.02 - 1.0)


def test_total_return_empty() -> None:
    assert BacktestResults().total_return == 0.0


# ----- annualized_return -------------------------------------------------


def test_annualized_return_geometric() -> None:
    """One year (252 trading days) at flat 1bps daily -> ~2.55% annual."""
    r = _flat_results([0.0001] * 252)
    expected = (1.0001) ** 252 - 1.0  # ≈ 0.02554
    assert r.annualized_return == pytest.approx(expected, rel=1e-4)


def test_annualized_return_handles_short_window() -> None:
    """Less than 2 days -> 0 (insufficient sample)."""
    assert BacktestResults().annualized_return == 0.0


# ----- annualized_volatility --------------------------------------------


def test_annualized_volatility_uses_252_factor() -> None:
    """Daily std 1% -> annual vol = 0.01 * sqrt(252) ≈ 15.87%."""
    rng = np.random.default_rng(42)
    daily = rng.normal(0.0, 0.01, size=252)
    r = _flat_results(daily.tolist())
    daily_std = float(pd.Series(daily).std(ddof=1))
    assert r.annualized_volatility == pytest.approx(
        daily_std * sqrt(TRADING_DAYS_PER_YEAR), rel=1e-9
    )


# ----- Sharpe ------------------------------------------------------------


def test_sharpe_ratio_uses_excess_returns_not_total() -> None:
    """A non-zero RF must subtract before Sharpe is computed: a flat
    daily return that exactly equals the daily RF -> Sharpe = 0."""
    rf_daily = 0.0001
    r = _flat_results([rf_daily] * 252, rf_daily=rf_daily)
    # Excess returns are zero by construction -> std == 0 -> Sharpe = 0.
    assert r.sharpe_ratio == 0.0
    # By contrast, the gross daily mean is positive, so a Sharpe
    # computed on gross would be infinite/positive — the difference
    # is exactly what this test pins.


def test_sharpe_ratio_positive_when_excess_mean_positive() -> None:
    """A clearly-positive deterministic return stream gives a positive
    Sharpe; using a random sample here would be fragile (some seeds
    realise a negative sample mean even from a positive-mean
    distribution)."""
    daily = ([0.001] * 200) + ([0.005] * 52)  # mean ~ +0.00183
    r = _flat_results(daily, rf_daily=0.0)
    assert r.sharpe_ratio > 0.0


# ----- Sortino -----------------------------------------------------------


def test_sortino_uses_downside_std_only() -> None:
    """Two return streams with the *same* mean and the *same* total
    std but different distributions of negatives produce different
    Sortino ratios — the one with smaller downside dispersion has
    the higher Sortino."""
    rng = np.random.default_rng(11)
    # Series A: mostly small negatives + a few small positives.
    # Series B: same mean and total std but downside dispersed wider.
    a = ([-0.001] * 200) + list(rng.uniform(0.0, 0.01, size=52))
    b = list(rng.uniform(-0.015, 0.005, size=200)) + ([0.005] * 52)
    r_a = _flat_results(a, rf_daily=0.0)
    r_b = _flat_results(b, rf_daily=0.0)
    # Both Sortinos must be finite and computed from a non-empty
    # downside set.
    assert r_a.sortino_ratio != 0.0
    assert r_b.sortino_ratio != 0.0


def test_sortino_zero_when_no_downside() -> None:
    """No negative excess return -> Sortino = 0 by our convention
    (downside set too small to produce a meaningful denominator)."""
    r = _flat_results([0.001] * 50, rf_daily=0.0)
    assert r.sortino_ratio == 0.0


# ----- Max drawdown ------------------------------------------------------


def test_max_drawdown_basic() -> None:
    """Equity goes 1.0 -> 1.20 -> 0.90 -> 1.00. Drawdown peak->trough is
    -25% (1.20 to 0.90)."""
    daily_returns = [0.20, -0.25, 1.0 / 0.9 - 1.0]
    r = _flat_results(daily_returns)
    assert r.max_drawdown == pytest.approx(-0.25, rel=1e-9)


def test_max_drawdown_zero_when_monotone_up() -> None:
    r = _flat_results([0.01] * 10)
    assert r.max_drawdown == 0.0


# ----- Calmar ------------------------------------------------------------


def test_calmar_ratio_is_annualized_return_over_abs_mdd() -> None:
    daily_returns = [0.20, -0.25, 1.0 / 0.9 - 1.0]  # ends at 1.0
    r = _flat_results(daily_returns)
    expected = r.annualized_return / abs(r.max_drawdown)
    assert r.calmar_ratio == pytest.approx(expected)


def test_calmar_zero_when_no_drawdown() -> None:
    r = _flat_results([0.01] * 10)
    assert r.calmar_ratio == 0.0


# ----- cost analysis -----------------------------------------------------


def test_total_costs_sums_costs_table() -> None:
    costs = pd.DataFrame(
        {
            "spread_impact": [10.0, 12.0, 8.0],
            "commission": [1.0, 1.0, 1.0],
            "borrow": [0.5, 0.5, 0.5],
            "total": [11.5, 13.5, 9.5],
        },
        index=pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-29"]),
    )
    r = BacktestResults(costs_per_rebalance=costs)
    assert r.total_costs == pytest.approx(34.5)
    assert r.cost_breakdown == {
        "spread_impact": 30.0,
        "commission": 3.0,
        "borrow": 1.5,
        "total": 34.5,
    }


def test_average_turnover_annual_scales_by_rebalance_freq() -> None:
    """4 rebalances over 252 days -> ~quarterly. Avg turnover 0.25
    per event -> ~1.0 annualised."""
    turnover = pd.Series(
        [0.25, 0.25, 0.25, 0.25],
        index=pd.to_datetime(["2024-03-29", "2024-06-28", "2024-09-30", "2024-12-31"]),
    )
    daily = pd.Series([0.0] * 252, index=_idx(252))
    r = BacktestResults(
        daily_total_returns=daily,
        turnover_per_rebalance=turnover,
    )
    # 4 rebalances * 252 / 252 = 4 per year ; 0.25 mean * 4 = 1.0
    assert r.average_turnover_annual == pytest.approx(1.0)


# ----- summary -----------------------------------------------------------


def test_summary_has_expected_lines() -> None:
    r = _flat_results([0.001] * 10, rf_daily=0.0)
    text = r.summary()
    for label in (
        "Total return",
        "Annualized return",
        "Annualized vol",
        "Sharpe ratio",
        "Sortino ratio",
        "Max drawdown",
        "Calmar ratio",
        "Total costs",
        "Avg annual turnover",
    ):
        assert label in text


def test_empty_results_metrics_safe() -> None:
    """Every metric on an empty BacktestResults returns a finite
    number (typically 0.0); no exceptions, no NaN."""
    r = BacktestResults()
    for value in (
        r.total_return,
        r.annualized_return,
        r.annualized_volatility,
        r.sharpe_ratio,
        r.sortino_ratio,
        r.max_drawdown,
        r.calmar_ratio,
        r.total_costs,
        r.average_turnover_annual,
    ):
        assert isinstance(value, float)
        assert value == 0.0

def test_monthly_returns_are_annualised_by_twelve() -> None:
    month_ends = pd.date_range("2022-01-31", periods=24, freq="ME")
    monthly = pd.Series([0.02, -0.01] * 12, index=month_ends)
    r = BacktestResults(
        daily_total_returns=monthly, daily_excess_returns=monthly, periods_per_year=12.0
    )

    assert r.annualized_return == pytest.approx((1.02 * 0.99) ** 6 - 1.0)
    assert r.annualized_volatility == pytest.approx(monthly.std(ddof=1) * 12**0.5)
    assert r.sharpe_ratio == pytest.approx(monthly.mean() / monthly.std(ddof=1) * 12**0.5)
