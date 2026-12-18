"""The validation scripts' CAPM regressions subtract the month's own
risk-free rate, not a flat constant.

A strategy that earns exactly the risk-free return every month has zero
excess return, hence zero beta and zero alpha, whatever the market did.
With a flat RF assumption that only holds if the real RF happened to
equal the constant every month.
"""

from __future__ import annotations

import pandas as pd
import pytest
from scripts.validate_combined import _capm_beta_alpha
from scripts.validate_factor import _strategy_market_only

from equity_research.backtester.rates import MonthlyRateProvider

_BUSINESS_DAYS = pd.bdate_range("2024-01-01", "2024-06-28")
_RF_BY_MONTH = pd.Series(
    [0.0010, 0.0020, 0.0030, 0.0040, 0.0035, 0.0045],
    index=pd.date_range("2024-01-31", periods=6, freq="ME"),
    name="rf",
)


def _earns_exactly_rf() -> pd.Series:
    """Daily returns that compound to each month's RF: the whole month's
    return lands on its last business day."""
    daily = pd.Series(0.0, index=_BUSINESS_DAYS)
    last_days = daily.groupby(daily.index.to_period("M")).tail(1).index
    for day in last_days:
        daily[day] = _RF_BY_MONTH[day.to_period("M").to_timestamp(how="end").normalize()]
    return daily


def _volatile_market() -> pd.Series:
    moves = [0.012, -0.007, 0.004, -0.011, 0.009, 0.002, -0.003]
    return pd.Series(
        [moves[i % len(moves)] for i in range(len(_BUSINESS_DAYS))], index=_BUSINESS_DAYS
    )


def test_factor_script_market_regression_uses_monthly_rf() -> None:
    analysis = _strategy_market_only(
        _earns_exactly_rf(), _volatile_market(), rf=MonthlyRateProvider(_RF_BY_MONTH)
    )

    assert analysis.market_beta == pytest.approx(0.0, abs=1e-12)
    assert analysis.market_alpha_monthly == pytest.approx(0.0, abs=1e-12)


def test_combined_script_market_regression_uses_monthly_rf() -> None:
    capm = _capm_beta_alpha(
        _earns_exactly_rf(), _volatile_market(), rf=MonthlyRateProvider(_RF_BY_MONTH)
    )

    assert capm.beta == pytest.approx(0.0, abs=1e-12)
    assert capm.alpha_monthly == pytest.approx(0.0, abs=1e-12)
