"""How validate_timing judges a strategy against SPY."""

from __future__ import annotations

import pandas as pd
import pytest
from scripts.validate_timing import Verdict, judge, spy_mix_at_same_volatility

from equity_research.backtester.results import BacktestResults

_DAYS = pd.bdate_range("2024-01-01", periods=252)
_SPY_MOVES = [0.012, -0.010, 0.004, -0.006, 0.009, 0.002, -0.003]
_SPY_EXCESS = pd.Series([_SPY_MOVES[i % 7] for i in range(252)], index=_DAYS)
_CASH = pd.Series(0.0001, index=_DAYS)


def _measured(returns: pd.Series) -> BacktestResults:
    return BacktestResults(
        daily_total_returns=returns,
        daily_excess_returns=returns - _CASH,
        daily_portfolio_value=(1.0 + returns).cumprod(),
    )


def test_the_spy_mix_has_the_strategy_volatility_and_the_spy_sharpe() -> None:
    spy = _measured(_SPY_EXCESS + _CASH)
    calm = _measured(0.3 * _SPY_EXCESS.iloc[::-1].set_axis(_DAYS) + _CASH)

    mix = spy_mix_at_same_volatility(calm, spy, _CASH)

    assert mix.annualized_volatility == pytest.approx(calm.annualized_volatility)
    assert mix.sharpe_ratio == pytest.approx(spy.sharpe_ratio)
    assert spy.max_drawdown < mix.max_drawdown < 0.0


@pytest.mark.parametrize(
    ("strategy_excess", "expected"),
    [
        # More return at the same risk.
        (_SPY_EXCESS + 0.0005, Verdict.BEATS_RETURN),
        # The worst days avoided, at a smaller size.
        (0.6 * _SPY_EXCESS.clip(lower=-0.007), Verdict.BEATS_RISK_ADJUSTED),
        # Half SPY, half T-bills: smaller drawdown, but anyone can do that.
        (0.5 * _SPY_EXCESS, Verdict.MISSES),
        (_SPY_EXCESS - 0.0005, Verdict.MISSES),
    ],
)
def test_verdict(strategy_excess: pd.Series, expected: Verdict) -> None:
    spy = _measured(_SPY_EXCESS + _CASH)

    assert judge(_measured(strategy_excess + _CASH), spy, _CASH) is expected
