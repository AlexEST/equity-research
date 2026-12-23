"""Market-timing exposure rules and their application to a return stream."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pandas as pd
import pytest

from equity_research.portfolio.market_timing import (
    fill_next_session,
    time_portfolio,
    trend_exposure,
    vol_target_exposure,
)

_SESSIONS = pd.bdate_range("2020-01-01", "2021-12-31")
_MONTH_ENDS = [d.date() for d in pd.Series(_SESSIONS, index=_SESSIONS).resample("BME").last()]


def _constant_returns(daily: float) -> pd.Series:
    return pd.Series(daily, index=_SESSIONS)


def _alternating_returns(size: float) -> pd.Series:
    return pd.Series([size if i % 2 else -size for i in range(len(_SESSIONS))], index=_SESSIONS)


@pytest.mark.parametrize(("daily", "expected"), [(0.001, 1.0), (-0.001, 0.0)])
def test_trend_is_invested_only_above_its_moving_average(daily: float, expected: float) -> None:
    exposure = trend_exposure(_constant_returns(daily), _MONTH_ENDS, months=10)

    assert set(exposure) == {expected}
    # Ten month-ends are needed before the average exists.
    assert exposure.index[0] == pd.Timestamp(_MONTH_ENDS[9])
    assert len(exposure) == len(_MONTH_ENDS) - 9


@pytest.mark.parametrize(
    ("daily_move", "expected"),
    [
        (0.02, 0.12 / (0.02 * 252**0.5)),  # ~32% vol: scaled down
        (0.001, 1.0),  # ~1.6% vol: never above fully invested
    ],
)
def test_vol_target_scales_down_and_never_borrows(daily_move: float, expected: float) -> None:
    exposure = vol_target_exposure(
        _alternating_returns(daily_move), _MONTH_ENDS, annual_vol_target=0.12, lookback_days=20
    )

    # Sample std of an alternating series is slightly above the move itself.
    assert exposure.iloc[-1] == pytest.approx(expected, rel=0.03)
    assert exposure.max() <= 1.0


def _trend(returns: pd.Series) -> pd.Series:
    return trend_exposure(returns, _MONTH_ENDS, months=10)


def _vol_target(returns: pd.Series) -> pd.Series:
    return vol_target_exposure(returns, _MONTH_ENDS, annual_vol_target=0.12, lookback_days=21)


@pytest.mark.parametrize("rule", [_trend, _vol_target])
def test_decisions_do_not_depend_on_later_returns(rule: Callable[[pd.Series], pd.Series]) -> None:
    seen = _alternating_returns(0.01)
    cut = pd.Timestamp("2021-06-30")
    crash_later = seen.where(seen.index <= cut, -0.05)

    pd.testing.assert_series_equal(rule(seen).loc[:cut], rule(crash_later).loc[:cut])


def test_a_decision_is_filled_at_the_next_session_close() -> None:
    friday, monday = pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-03")

    fills = fill_next_session(pd.Series({friday: 0.4}), _SESSIONS)

    assert fills.to_dict() == {monday: 0.4}


def test_a_decision_on_the_last_session_has_no_fill() -> None:
    fills = fill_next_session(pd.Series({_SESSIONS[-1]: 0.4}), _SESSIONS)

    assert fills.empty


def _days(*values: float) -> pd.Series:
    return pd.Series(values, index=pd.bdate_range("2020-03-02", periods=len(values)))


def test_fully_invested_portfolio_is_unchanged() -> None:
    returns = _days(0.01, -0.02, 0.03)
    before = pd.Series({pd.Timestamp(date(2020, 2, 28)): 1.0})

    timed = time_portfolio(returns, before, _days(*[0.0001] * 3), round_trip_bps=10.0)

    pd.testing.assert_series_equal(timed.returns, returns, check_names=False)


def test_exit_takes_effect_after_the_fill_day_and_pays_one_way_cost() -> None:
    returns = _days(0.10, -0.10, -0.50, -0.50)
    fills = pd.Series({pd.Timestamp("2020-02-28"): 1.0, returns.index[1]: 0.0})

    timed = time_portfolio(returns, fills, _days(*[0.001] * 4), round_trip_bps=10.0)

    # Selling the whole book costs half of the 10 bps round trip.
    expected = [0.10, 0.90 * (1 - 0.0005) - 1, 0.001, 0.001]
    assert timed.returns.tolist() == pytest.approx(expected)
    assert timed.exposure.tolist() == [1.0, 1.0, 0.0, 0.0]


def test_partial_exposure_earns_cash_on_the_rest_and_drifts() -> None:
    returns = _days(0.10, 0.10)
    half = pd.Series({pd.Timestamp("2020-02-28"): 0.5})

    timed = time_portfolio(returns, half, _days(0.0, 0.0), round_trip_bps=10.0)

    assert timed.returns.iloc[0] == pytest.approx(0.05)
    assert timed.exposure.iloc[1] == pytest.approx(0.55 / 1.05)
    assert timed.returns.iloc[1] == pytest.approx(0.1 * 0.55 / 1.05)


def test_portfolio_without_a_decision_before_its_first_day_is_refused() -> None:
    returns = _days(0.01, 0.01)
    too_late = pd.Series({returns.index[0]: 1.0})

    with pytest.raises(ValueError, match="no exposure"):
        time_portfolio(returns, too_late, _days(0.0, 0.0), round_trip_bps=10.0)


def test_vol_target_borrows_up_to_the_limit_it_is_given() -> None:
    calm = _alternating_returns(0.0001)

    exposure = vol_target_exposure(
        calm, _MONTH_ENDS, annual_vol_target=0.12, lookback_days=20, max_exposure=1.5
    )

    assert exposure.tolist() == pytest.approx([1.5] * len(exposure))
