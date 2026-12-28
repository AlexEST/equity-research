"""Mixes and verdict of ``scripts/validate_gold_and_trend.py`` on made-up returns."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scripts.validate_gold_and_trend import (
    BLEND,
    GOLD,
    TREND,
    WITH_BOTH,
    WITH_CASH,
    WITH_GOLD,
    Decision,
    build_mixes,
    decide,
    trend_fund_returns,
)
from scripts.validate_long_history import LongHistory

_MONTHS = pd.date_range("1985-01-31", "2026-05-31", freq="ME", name="date")
_CASH = pd.Series(0.002, _MONTHS)
_SWING = pd.Series(np.resize([1.0, -1.0], len(_MONTHS)), _MONTHS)
_CRASHES = pd.Series(_MONTHS.strftime("%Y-%m").isin(["1987-10", "2008-10", "2020-03"]), _MONTHS)


def _stocks() -> LongHistory:
    """Swings around a drift with one crash in each period; the blend falls less."""
    market = (0.008 + 0.04 * _SWING).mask(_CRASHES, -0.30)
    blend = (0.009 + 0.04 * _SWING).mask(_CRASHES, -0.28)
    return LongHistory(portfolios=pd.DataFrame({"blend": blend}), market=market, cash=_CASH)


def _mixes(diversifier: pd.Series) -> LongHistory:
    return build_mixes(_stocks(), "blend", pd.DataFrame({GOLD: diversifier, TREND: diversifier}))


# Earns like stocks, swings against them and gains in their crashes.
_HELPS = (0.008 - 0.02 * _SWING).mask(_CRASHES, 0.10)
# Since 2014 it still softens the crash but costs too much in between.
_FADED = _HELPS.where((_MONTHS < "2014-01-01") | _CRASHES, -0.004)
_CRASHES_TOO = (0.030 - 0.02 * _SWING).mask(_CRASHES, -0.60)
_BARELY = _HELPS - 0.0085 + 0.03 * pd.Series(np.sin(np.arange(len(_MONTHS)) / 40.0), _MONTHS)


@pytest.mark.parametrize(
    ("in_library", "in_own_years", "expected"),
    [
        pytest.param(_HELPS, _HELPS, Decision(True, True, True), id="helps everywhere"),
        pytest.param(_FADED, _HELPS, Decision(False, True, False), id="faded in the library"),
        pytest.param(_HELPS, _FADED, Decision(False, True, False), id="fails the own blend"),
        pytest.param(
            _CRASHES_TOO, _CRASHES_TOO, Decision(False, True, False), id="falls with stocks"
        ),
    ],
)
def test_decision(in_library: pd.Series, in_own_years: pd.Series, expected: Decision) -> None:
    own_blend = _mixes(in_own_years).window("2014-02-01", "2026-04-30")

    assert decide(_mixes(in_library), own_blend) == expected


def test_a_small_unsteady_gain_is_not_proven() -> None:
    library = _mixes(_BARELY)

    assert not decide(library, library).is_proven


def test_every_mix_keeps_four_fifths_in_the_blend() -> None:
    parts = pd.DataFrame({GOLD: 0.05, TREND: -0.03}, index=_MONTHS[1:])

    mixes = build_mixes(_stocks(), "blend", parts)

    first = mixes.portfolios.iloc[0]
    assert mixes.portfolios.index[0] == mixes.market.index[0] == _MONTHS[1]
    assert first[WITH_CASH] == pytest.approx(0.8 * first[BLEND] + 0.2 * 0.002)
    assert first[WITH_GOLD] == pytest.approx(0.8 * first[BLEND] + 0.2 * 0.05)
    assert first[WITH_BOTH] == pytest.approx(0.8 * first[BLEND] + 0.1 * 0.05 - 0.1 * 0.03)


def test_a_trend_fund_earns_interest_and_pays_trading_and_fees() -> None:
    flat_factor = pd.Series(0.0, _MONTHS)

    fund = trend_fund_returns(flat_factor, _CASH)

    # 0.2% interest less 1% and 2% a year is a loss, so no performance fee.
    assert fund.to_numpy() == pytest.approx(0.002 - 0.03 / 12)
