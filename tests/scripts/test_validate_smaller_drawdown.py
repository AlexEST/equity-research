"""The portfolios and the goal of ``scripts/validate_smaller_drawdown.py``."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from scripts.validate_smaller_drawdown import (
    build_portfolios,
    compare,
    index_with_t_bills,
    load_market,
)
from scripts.validate_timing import Market

from equity_research.data.factors.french import FrenchDataFetcher

_SESSIONS = pd.bdate_range("1926-07-01", "2023-12-31")
_CASH = pd.Series(0.0001, _SESSIONS)


def _index() -> pd.Series:
    """A calm drift upwards with a 40% slump in the middle of each decade."""
    returns = pd.Series([0.004 if i % 2 else -0.003 for i in range(len(_SESSIONS))], _SESSIONS)
    slump = (_SESSIONS.year % 10 == 5) & (_SESSIONS.month <= 2)
    return returns.mask(slump, -0.0122)


def test_the_mixes_hold_their_weights_and_pay_for_what_they_borrow() -> None:
    bonds = pd.Series(0.0002, _SESSIONS[_SESSIONS >= "1962-01-03"])

    portfolios = build_portfolios(_index(), bonds, _CASH)

    day = pd.Timestamp("1970-06-01")
    balanced = 0.6 * _index().loc[day] + 0.4 * 0.0002
    assert portfolios["60/40"].index[0] == bonds.index[0]
    assert portfolios["60/40"].loc[day] == pytest.approx(balanced)
    assert portfolios["90/60 (60/40 at 150%)"].loc[day] == pytest.approx(
        1.5 * balanced - 0.5 * (0.0001 + 0.01 / 252)
    )


@pytest.mark.parametrize(
    ("cushion", "drag", "meets_goal", "is_close"),
    [
        pytest.param(0.5, 0.0, True, True, id="smaller slumps at the same drift"),
        pytest.param(0.5, 0.0003, False, False, id="smaller slumps, dearly paid for"),
        pytest.param(1.0, 0.0, False, True, id="the index itself"),
    ],
)
def test_the_goal_needs_the_sharpe_and_a_smaller_drawdown(
    cushion: float, drag: float, meets_goal: bool, is_close: bool
) -> None:
    index = _index()
    slumps = index < -0.01
    portfolio = index.mask(slumps, index * cushion) - drag

    by_period = compare("made up", portfolio, Market(spy=index, cash=_CASH))

    assert [c.meets_goal for c in by_period] == [meets_goal] * 3
    assert [c.is_close for c in by_period] == [is_close] * 3


def test_t_bills_buy_a_smaller_drawdown_with_return_and_not_with_sharpe() -> None:
    market = Market(spy=_index(), cash=_CASH)

    full, half = (index_with_t_bills(market, share)["1994-2013"] for share in (1.0, 0.5))

    assert half.sharpe_ratio == pytest.approx(full.sharpe_ratio)
    assert full.max_drawdown < half.max_drawdown < 0.0
    assert half.annualized_return < full.annualized_return


def test_each_month_of_cash_adds_up_to_the_published_t_bill_return(tmp_path: Path) -> None:
    days = pd.DatetimeIndex(["1926-07-01", "1926-07-02", "1926-08-02"], name="date")
    pd.DataFrame({"mkt_rf": pd.Series([0.01, 0.02, 0.03], days)}).to_parquet(
        tmp_path / "mkt_rf_daily.parquet"
    )
    month_ends = pd.DatetimeIndex(["1926-07-31", "1926-08-31"], name="date")
    pd.DataFrame({"rf": pd.Series([0.002, 0.003], month_ends)}).to_parquet(
        tmp_path / "rf_monthly.parquet"
    )

    market = load_market(FrenchDataFetcher(cache_dir=tmp_path))

    assert market.cash.tolist() == pytest.approx([0.001, 0.001, 0.003])
    assert market.spy.tolist() == pytest.approx([0.011, 0.021, 0.033])
