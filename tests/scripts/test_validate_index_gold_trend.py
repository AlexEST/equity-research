"""Mix and verdict of ``scripts/validate_index_gold_trend.py`` on made-up returns."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scripts.validate_gold_and_trend import GOLD, TREND
from scripts.validate_index_gold_trend import (
    CASH,
    INDEX,
    WITH_BOTH,
    WITH_CASH,
    Decision,
    build_test,
    decide,
    in_euros,
)
from scripts.validate_long_history import LongHistory

_MONTHS = pd.date_range("1985-01-31", "2026-05-31", freq="ME", name="date")
_SWING = pd.Series(np.resize([1.0, -1.0], len(_MONTHS)), _MONTHS)
_CRASHES = pd.Series(_MONTHS.strftime("%Y-%m").isin(["1987-10", "2008-10", "2020-03"]), _MONTHS)
_SINCE_2014 = pd.Series(_MONTHS.year >= 2014, _MONTHS)
_CASH_RATE = 0.002

# Earns like stocks and gains when they crash.
_HELPS = pd.Series(0.007, _MONTHS).mask(_CRASHES, 0.15)
_FADED = _HELPS.mask(_SINCE_2014 & ~_CRASHES, -0.012)
_FALLS_A_LITTLE = pd.Series(0.007, _MONTHS).mask(_CRASHES, 0.02)
_COSTS_TOO_MUCH = pd.Series(-0.002, _MONTHS).mask(_CRASHES, 0.15)


def _test(gold_and_trend: pd.Series) -> LongHistory:
    """An index that swings around a drift and falls 30% once in each period."""
    returns = pd.DataFrame(
        {
            INDEX: (0.009 + 0.03 * _SWING).mask(_CRASHES, -0.30),
            GOLD: gold_and_trend,
            TREND: gold_and_trend,
            CASH: _CASH_RATE,
        }
    )
    return build_test(returns, "index")


@pytest.mark.parametrize(
    ("dollars", "euros", "expected"),
    [
        pytest.param(_HELPS, _HELPS, Decision(True, True, True, True), id="worth holding"),
        pytest.param(_HELPS, _FADED, Decision(True, False, False, True), id="faded in euros"),
        pytest.param(
            _HELPS,
            _FALLS_A_LITTLE,
            Decision(True, False, True, True),
            id="cuts too little in euros",
        ),
        pytest.param(
            _FADED, _HELPS, Decision(True, True, False, False), id="fades in the last period"
        ),
        pytest.param(
            _FALLS_A_LITTLE,
            _FALLS_A_LITTLE,
            Decision(False, False, True, True),
            id="drawdown a fifth smaller is not enough",
        ),
        pytest.param(
            _COSTS_TOO_MUCH,
            _COSTS_TOO_MUCH,
            Decision(False, False, False, False),
            id="more than a point a year behind",
        ),
    ],
)
def test_decision(dollars: pd.Series, euros: pd.Series, expected: Decision) -> None:
    decision = decide(_test(dollars), _test(euros).window("1999-02-01", None))

    assert decision == expected
    assert decision.is_worth_holding == all(
        (expected.holds_up_in_dollars, expected.holds_up_in_euros, expected.reaches_goal)
    )


def test_the_mix_holds_four_fifths_in_the_index() -> None:
    returns = pd.DataFrame({INDEX: 0.02, GOLD: -0.03, TREND: 0.04, CASH: _CASH_RATE}, index=_MONTHS)
    returns.loc[_MONTHS[0], GOLD] = np.nan

    portfolios = build_test(returns, "index").portfolios

    assert portfolios.index[0] == _MONTHS[1]
    assert portfolios[WITH_BOTH].to_numpy() == pytest.approx(0.8 * 0.02 - 0.1 * 0.03 + 0.1 * 0.04)
    assert portfolios[WITH_CASH].to_numpy() == pytest.approx(0.8 * 0.02 + 0.2 * _CASH_RATE)


def test_a_dearer_euro_costs_its_holder_part_of_the_dollar_return() -> None:
    dollars_per_euro = pd.Series([1.00, 1.10, 1.10, 0.99], _MONTHS[:4])
    dollar_returns = pd.Series([0.05, 0.10, 0.10, 0.00], _MONTHS[:4])

    euro_returns = in_euros(dollar_returns, dollars_per_euro)

    assert euro_returns.iloc[1:].to_list() == pytest.approx([0.0, 0.10, 1.10 / 0.99 - 1.0])
