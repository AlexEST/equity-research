"""The verdict of ``scripts/validate_blend.py`` on made-up return streams."""

from __future__ import annotations

import pandas as pd
import pytest
from scripts.validate_blend import (
    best_month_against_spy,
    evaluate_blend,
    passes,
    without_month,
    yearly_returns,
)
from scripts.validate_timing import Market, Verdict

_SESSIONS = pd.bdate_range("2014-01-31", "2026-05-08")
_HOLDOUT = pd.Timestamp("2025-01-01") <= _SESSIONS


def _spy() -> pd.Series:
    """Up 0.3% and down 0.2% in turn: a drift with some volatility."""
    return pd.Series([0.003 if i % 2 == 0 else -0.002 for i in range(len(_SESSIONS))], _SESSIONS)


@pytest.mark.parametrize(
    ("edge_until_2024", "edge_from_2025", "expected", "passed"),
    [
        pytest.param(0.0002, 0.0002, (Verdict.BEATS_RETURN,) * 2, True, id="ahead in both"),
        pytest.param(
            0.0002, -0.0002, (Verdict.BEATS_RETURN, Verdict.MISSES), False, id="ahead only so far"
        ),
        pytest.param(
            -0.0002, 0.0002, (Verdict.MISSES, Verdict.BEATS_RETURN), False, id="ahead only lately"
        ),
    ],
)
def test_the_blend_passes_only_if_it_meets_the_goal_in_both_periods(
    edge_until_2024: float,
    edge_from_2025: float,
    expected: tuple[Verdict, Verdict],
    passed: bool,
) -> None:
    spy = _spy()
    edge = pd.Series(edge_until_2024, _SESSIONS).mask(_HOLDOUT, edge_from_2025)
    market = Market(spy=spy, cash=pd.Series(0.00005, _SESSIONS))

    evaluations = evaluate_blend(spy + edge, market)

    assert tuple(e.verdict for e in evaluations) == expected
    assert passes(evaluations) is passed


def test_each_period_is_measured_on_its_own_days() -> None:
    market = Market(spy=_spy(), cash=pd.Series(0.0, _SESSIONS))

    check, holdout = evaluate_blend(_spy(), market)

    assert check.blend.daily_total_returns.index[-1] == pd.Timestamp("2024-12-31")
    assert holdout.blend.daily_total_returns.index[0] == pd.Timestamp("2025-01-01")
    assert check.spy.total_return == pytest.approx(check.blend.total_return)


def test_yearly_returns_compound_the_days_of_each_year() -> None:
    days = pd.DatetimeIndex(["2024-12-30", "2024-12-31", "2025-01-02"])

    by_year = yearly_returns(pd.Series([0.10, 0.10, -0.05], days))

    assert by_year.to_dict() == pytest.approx({2024: 0.21, 2025: -0.05})


def test_the_best_month_is_the_one_with_the_largest_lead_over_spy() -> None:
    days = pd.DatetimeIndex(["2025-01-30", "2025-02-27", "2025-02-28", "2025-03-31"])
    # March has the highest return of the blend, February the largest lead.
    blend = pd.Series([0.01, 0.02, 0.02, 0.06], days)
    spy = pd.Series([0.02, 0.00, 0.01, 0.05], days)

    best = best_month_against_spy(blend, spy)

    assert best == pd.Period("2025-02", freq="M")
    assert without_month(blend, best).index.tolist() == [days[0], days[3]]
