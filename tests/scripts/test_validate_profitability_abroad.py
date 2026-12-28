"""Portfolios and verdict of ``scripts/validate_profitability_abroad.py``."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scripts.validate_long_history import LongHistory
from scripts.validate_profitability_abroad import (
    WITH_INDEX,
    WITH_PROFITABILITY,
    Decision,
    build_region,
    decide,
    hold_both,
)

from equity_research.data.factors.french import Region

_MONTHS = pd.date_range("1990-11-30", "2026-10-31", freq="ME", name="date")


def _monthly(values: float | np.ndarray) -> pd.Series:
    return pd.Series(values, index=_MONTHS)


def _region(region: Region, seed: int, profitability_edge: pd.Series) -> LongHistory:
    """Momentum with an edge that comes and goes; profitability wins when
    momentum loses, on top of ``profitability_edge``."""
    market = _monthly(0.008 + np.random.default_rng(seed).normal(0.0, 0.04, len(_MONTHS)))
    momentum_luck = np.resize([0.04, -0.04], len(_MONTHS))
    return build_region(
        region,
        momentum=market + 0.002 + momentum_luck,
        profitability=0.8 * market + profitability_edge - momentum_luck,
        market=market,
        cash=_monthly(0.002),
    )


def test_portfolios_pay_costs_and_start_when_every_series_exists() -> None:
    region = build_region(
        Region.JAPAN,
        momentum=_monthly(0.04).iloc[1:],
        profitability=_monthly(0.03),
        market=_monthly(0.01),
        cash=_monthly(0.002),
    )

    momentum, profitability = 0.04 - 0.0139 / 12, 0.03 - 0.0058 / 12
    first = region.portfolios.iloc[0]
    assert region.portfolios.index[0] == region.market.index[0] == _MONTHS[1]
    assert first[WITH_PROFITABILITY] == pytest.approx((momentum + profitability) / 2)
    assert first[WITH_INDEX] == pytest.approx((momentum + 0.01) / 2)


def test_both_regions_weigh_the_same() -> None:
    europe = _region(Region.EUROPE, 1, _monthly(0.004))
    japan = _region(Region.JAPAN, 2, _monthly(0.004))

    both = hold_both(europe, japan)

    assert both.market.iloc[5] == pytest.approx((europe.market.iloc[5] + japan.market.iloc[5]) / 2)
    assert both.portfolios[WITH_INDEX].iloc[5] == pytest.approx(
        (europe.portfolios[WITH_INDEX].iloc[5] + japan.portfolios[WITH_INDEX].iloc[5]) / 2
    )


_STEADY = _monthly(0.004)
_LOST_SINCE_2014 = _STEADY.where(_MONTHS < "2014-01-01", -0.01)


@pytest.mark.parametrize(
    ("edge_in_japan", "expected"),
    [
        pytest.param(
            _STEADY,
            Decision(is_confirmed=True, is_proven=True, reaches_goal=True),
            id="helps in both regions",
        ),
        pytest.param(
            _LOST_SINCE_2014,
            Decision(is_confirmed=False, is_proven=True, reaches_goal=False),
            id="helps over the whole history, but no longer in Japan",
        ),
    ],
)
def test_the_lead_needs_both_regions_since_2014(
    edge_in_japan: pd.Series, expected: Decision
) -> None:
    europe = _region(Region.EUROPE, 1, _STEADY)
    japan = _region(Region.JAPAN, 2, edge_in_japan)

    assert decide(europe, japan) == expected
