"""What ``scripts/validate_combined.py`` writes down about its trades."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from scripts.validate_combined import before_costs, trading_log

from equity_research.backtester.results import BacktestResults

_JANUARY, _FEBRUARY = date(2024, 1, 31), date(2024, 2, 29)


def _sleeve() -> BacktestResults:
    """Buys names 1 and 2, then swaps 2 for 3 and 4. A rebalance day has
    two rows: the drifted old book and the new one."""
    days = pd.DatetimeIndex(["2024-01-31", "2024-02-29", "2024-02-29", "2024-03-01"])
    weights = pd.DataFrame(
        {
            1: [0.5, 0.6, 0.3, 0.3],
            2: [0.5, 0.4, float("nan"), float("nan")],
            3: [float("nan"), float("nan"), 0.3, 0.3],
            4: [float("nan"), float("nan"), 0.4, 0.4],
        },
        index=days,
    )
    return BacktestResults(
        daily_total_returns=pd.Series([-0.01, 0.02, 0.03], days.unique()),
        daily_gross_returns=pd.Series([0.0, 0.03, 0.03], days.unique()),
        weights_history=weights,
        turnover_per_rebalance=pd.Series({_JANUARY: 1.0, _FEBRUARY: 1.4}),
        # The account is worth 100 before the first trade and 101 before the second.
        daily_portfolio_value=pd.Series([99.0, 100.0, 103.0], days.unique()),
        costs_per_rebalance=pd.DataFrame(
            {"commission": [0.6, 0.2], "total": [1.0, 1.0]},
            index=pd.to_datetime([_JANUARY, _FEBRUARY]),
        ),
    )


def test_the_trading_log_counts_the_names_held_after_each_trade() -> None:
    log = trading_log({"momentum": _sleeve()})

    assert log.index.tolist() == [pd.Timestamp(_JANUARY), pd.Timestamp(_FEBRUARY)]
    assert log["momentum_names"].tolist() == [2, 3]
    assert log["momentum_turnover"].tolist() == [1.0, 1.4]


def test_the_trading_log_has_the_commission_as_a_share_of_the_account() -> None:
    log = trading_log({"momentum": _sleeve()})

    assert log["momentum_commission"].tolist() == pytest.approx([0.6 / 100.0, 0.2 / 101.0])


def test_before_costs_swaps_in_the_gross_returns_and_keeps_the_rebalance_dates() -> None:
    gross = before_costs(_sleeve())

    assert gross.total_return == pytest.approx(1.03 * 1.03 - 1.0)
    assert gross.turnover_per_rebalance.index.tolist() == [_JANUARY, _FEBRUARY]
