"""Mix and verdict of ``scripts/validate_real_funds.py`` on made-up returns."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scripts.validate_gold_and_trend import GOLD, TREND, WITH_BOTH
from scripts.validate_real_funds import (
    CASH,
    INDEX,
    LOW_VOL,
    MOMENTUM,
    Decision,
    build_test,
    decide,
)

_MONTHS = pd.date_range("2016-11-30", "2026-11-30", freq="ME", name="date")
_SWING = pd.Series(np.resize([1.0, -1.0], len(_MONTHS)), _MONTHS)
_CRASH = pd.Series(_MONTHS.strftime("%Y-%m") == "2020-03", _MONTHS)
_CASH_RATE = 0.001


def _returns(stocks: float, crash: float, gold_and_trend: float) -> pd.DataFrame:
    """Stock funds and an index that falls 30% once, all with the same swing."""
    swinging = pd.Series(stocks, _MONTHS) + 0.03 * _SWING
    return pd.DataFrame(
        {
            MOMENTUM: swinging.mask(_CRASH, crash),
            LOW_VOL: swinging.mask(_CRASH, crash),
            GOLD: gold_and_trend,
            TREND: gold_and_trend,
            INDEX: (0.010 + 0.03 * _SWING).mask(_CRASH, -0.30),
            CASH: _CASH_RATE,
        }
    )


@pytest.mark.parametrize(
    ("returns", "expected"),
    [
        pytest.param(
            _returns(stocks=0.011, crash=-0.20, gold_and_trend=0.008),
            Decision(True, True, True, True),
            id="holds up",
        ),
        pytest.param(
            _returns(stocks=0.011, crash=-0.29, gold_and_trend=0.008),
            Decision(True, False, True, True),
            id="drawdown a fifth smaller is not enough",
        ),
        pytest.param(
            _returns(stocks=0.0092, crash=-0.20, gold_and_trend=0.001),
            Decision(True, True, True, False),
            id="just under a point a year behind",
        ),
        pytest.param(
            _returns(stocks=0.0085, crash=-0.20, gold_and_trend=0.001),
            Decision(False, True, True, False),
            id="more than a point a year behind",
        ),
        pytest.param(
            _returns(stocks=0.0060, crash=-0.29, gold_and_trend=0.001),
            Decision(False, False, False, False),
            id="behind and falls as much",
        ),
    ],
)
def test_decision(returns: pd.DataFrame, expected: Decision) -> None:
    decision = decide(build_test(returns, "index"))

    assert decision == expected
    assert decision.holds_up == (expected.keeps_return and expected.cuts_drawdown)


def test_the_mix_holds_two_fifths_in_each_stock_fund_and_a_tenth_in_gold_and_trend() -> None:
    returns = pd.DataFrame(
        {MOMENTUM: 0.05, LOW_VOL: 0.02, GOLD: -0.03, TREND: 0.04, INDEX: 0.01, CASH: _CASH_RATE},
        index=_MONTHS,
    )

    mix = build_test(returns, "index").portfolios[WITH_BOTH]

    assert mix.to_numpy() == pytest.approx(0.4 * 0.05 + 0.4 * 0.02 - 0.1 * 0.03 + 0.1 * 0.04)


def test_only_months_with_a_return_of_every_fund_count() -> None:
    returns = _returns(stocks=0.011, crash=-0.20, gold_and_trend=0.008)
    returns.loc[_MONTHS[0], MOMENTUM] = np.nan
    returns.loc[_MONTHS[-1], CASH] = np.nan

    history = build_test(returns, "index")

    assert list(history.market.index) == list(_MONTHS[1:-1])
