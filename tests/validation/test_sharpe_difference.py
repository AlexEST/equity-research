"""Paired block bootstrap for the difference of two Sharpe ratios."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from equity_research.validation.sharpe_difference import bootstrap_sharpe_difference

_DAYS = pd.bdate_range("2010-01-01", periods=2520)


def _noise(seed: int, mean: float) -> pd.Series:
    return pd.Series(np.random.default_rng(seed).normal(mean, 0.01, len(_DAYS)), index=_DAYS)


def test_identical_series_differ_by_exactly_nothing() -> None:
    market = _noise(1, 0.0004)

    found = bootstrap_sharpe_difference(market, market, seed=7)

    assert (found.difference, found.ci_low, found.ci_high) == (0.0, 0.0, 0.0)


def test_scaling_a_series_does_not_create_a_difference() -> None:
    market = _noise(1, 0.0004)

    found = bootstrap_sharpe_difference(0.5 * market, market, seed=7)

    assert found.difference == pytest.approx(0.0, abs=1e-12)
    assert found.ci_high == pytest.approx(0.0, abs=1e-9)


def test_a_constant_daily_edge_is_detected() -> None:
    market = _noise(1, 0.0004)

    found = bootstrap_sharpe_difference(market + 0.0003, market, seed=7)

    assert found.difference == pytest.approx(0.0003 / market.std() * 252**0.5)
    assert found.ci_low > 0.0


def test_unrelated_series_of_equal_quality_are_not_told_apart() -> None:
    found = bootstrap_sharpe_difference(_noise(1, 0.0004), _noise(2, 0.0004), seed=7)

    assert found.ci_low < found.difference < found.ci_high
    # Two independent 10-year Sharpes differ with a standard error of about sqrt(2/10).
    assert found.ci_high - found.ci_low == pytest.approx(2 * 1.96 * (2 / 10) ** 0.5, rel=0.15)


def test_the_same_seed_gives_the_same_interval() -> None:
    a, b = _noise(1, 0.0004), _noise(2, 0.0004)

    assert bootstrap_sharpe_difference(a, b, seed=3) == bootstrap_sharpe_difference(a, b, seed=3)


def test_series_on_different_days_are_refused() -> None:
    market = _noise(1, 0.0004)

    with pytest.raises(ValueError, match="same days"):
        bootstrap_sharpe_difference(market.iloc[1:], market, seed=7)


def test_monthly_series_are_annualised_by_twelve() -> None:
    market = _noise(1, 0.004).iloc[:600]

    found = bootstrap_sharpe_difference(
        market + 0.003, market, seed=7, periods_per_year=12, block_length=12
    )

    assert found.difference == pytest.approx(0.003 / market.std() * 12**0.5)
