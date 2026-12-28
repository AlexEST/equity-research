"""The verdict of ``scripts/validate_holding_buffer.py`` on made-up runs."""

from __future__ import annotations

import pandas as pd
import pytest
from scripts.validate_holding_buffer import BlendRun, Decision, decide, measure_effect
from scripts.validate_timing import Market

_SESSIONS = pd.bdate_range("2014-01-31", "2026-05-08")
_COLUMNS = ("momentum", "low_vol", "combined")
_COST_A_DAY = 0.00004
_YEARLY_DAYS = 252


def _constant(a_day: float) -> pd.Series:
    return pd.Series(a_day, _SESSIONS)


def _stocks() -> pd.Series:
    """Up 0.3% and down 0.2% in turn: a drift with some volatility."""
    return pd.Series([0.003 if i % 2 == 0 else -0.002 for i in range(len(_SESSIONS))], _SESSIONS)


def _run(gross: pd.Series, cost_a_day: float = _COST_A_DAY) -> BlendRun:
    return BlendRun(
        net=pd.DataFrame(dict.fromkeys(_COLUMNS, gross - cost_a_day)),
        gross=pd.DataFrame(dict.fromkeys(_COLUMNS, gross)),
        trading=pd.DataFrame(index=_SESSIONS),
    )


def _market(spy: pd.Series) -> Market:
    return Market(spy=spy, cash=_constant(0.00002))


_FROM_2025 = pd.Timestamp("2025-01-01") <= _SESSIONS
_FIRST_HALF = pd.Timestamp("2020-01-01") > _SESSIONS
_STEADY = _constant(0.00002)
_BARELY_AHEAD = _constant(-0.00027).mask(_FIRST_HALF, 0.0003)


@pytest.mark.parametrize(
    ("cap_edge", "equal_edge", "expected"),
    [
        pytest.param(_STEADY, _STEADY, Decision(True, True, True), id="better in both, steadily"),
        pytest.param(_STEADY, -_STEADY, Decision(False, False, True), id="better with cap only"),
        pytest.param(-_STEADY, _STEADY, Decision(False, False, True), id="better with equal only"),
        pytest.param(
            _STEADY, _BARELY_AHEAD, Decision(True, False, True), id="one gain may be luck"
        ),
        pytest.param(
            _constant(0.0002).mask(_FROM_2025, -0.0002),
            _STEADY,
            Decision(True, True, False),
            id="behind SPY from 2025 on",
        ),
    ],
)
def test_decision(cap_edge: pd.Series, equal_edge: pd.Series, expected: Decision) -> None:
    """The edge is what the rule adds a day to the return after costs."""
    stocks = _stocks()
    at_once = {"cap": _run(stocks), "equal": _run(stocks)}
    buffered = {"cap": _run(stocks + cap_edge), "equal": _run(stocks + equal_edge)}

    # SPY is a little behind the blends, by less than the edge of -0.0002.
    decision = decide(at_once, buffered, _market(stocks - 0.0001))

    assert decision == expected


def test_a_cheaper_book_of_the_same_stocks_gains_only_the_costs() -> None:
    effect = measure_effect(
        _run(_stocks(), cost_a_day=0.00006), _run(_stocks(), cost_a_day=0.00002), _market(_stocks())
    )

    assert effect.net_gain == pytest.approx(0.00004 * _YEARLY_DAYS, rel=0.15)
    assert effect.costs_saved == pytest.approx(effect.net_gain)
    assert effect.gain_before_costs == pytest.approx(0.0, abs=1e-12)


def test_better_stocks_at_the_same_cost_are_not_counted_as_costs_saved() -> None:
    effect = measure_effect(_run(_stocks()), _run(_stocks() + 0.00004), _market(_stocks()))

    assert effect.net_gain == pytest.approx(0.00004 * _YEARLY_DAYS, rel=0.15)
    # The same cost a day takes a little more from a faster growing account.
    assert effect.costs_saved == pytest.approx(0.0, abs=2e-4)
    assert effect.gain_before_costs == pytest.approx(effect.net_gain, abs=2e-4)
