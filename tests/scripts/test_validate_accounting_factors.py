"""Inputs and verdict of ``scripts/validate_accounting_factors.py``."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scripts.validate_accounting_factors import (
    PROFITABILITY,
    QUARTERS,
    VALUE,
    Decision,
    add_accounting_factors,
    decide,
)
from scripts.validate_long_history import HALF_AND_HALF, LOW_VOL, MOMENTUM, LongHistory

_MONTHS = pd.date_range("1963-07-31", "2026-10-31", freq="ME", name="date")


def _monthly(values: float | np.ndarray) -> pd.Series:
    return pd.Series(values, index=_MONTHS)


def _history(momentum: pd.Series, low_vol: pd.Series, market: pd.Series) -> LongHistory:
    portfolios = pd.DataFrame({MOMENTUM: momentum, LOW_VOL: low_vol})
    portfolios[HALF_AND_HALF] = portfolios.mean(axis=1)
    return LongHistory(portfolios=portfolios, market=market, cash=_monthly(0.002))


def test_new_portfolios_pay_costs_and_every_part_weighs_the_same() -> None:
    history = _history(_monthly(0.04), _monthly(0.02), _monthly(0.01))
    cost = 0.0058 / 12

    extended = add_accounting_factors(
        history, profitability=_monthly(0.03).iloc[1:], value=_monthly(0.05)
    )

    first = extended.portfolios.iloc[0]
    assert extended.portfolios.index[0] == _MONTHS[1]
    assert first[PROFITABILITY] == pytest.approx(0.03 - cost)
    assert first[VALUE] == pytest.approx(0.05 - cost)
    assert first["Thirds with profitability"] == pytest.approx((0.09 - cost) / 3)
    assert first["Thirds with value"] == pytest.approx((0.11 - cost) / 3)
    assert first[QUARTERS] == pytest.approx((0.14 - 2 * cost) / 4)


@pytest.mark.parametrize(
    ("drift", "expected"),
    [
        pytest.param(
            0.004,
            Decision(improves_blend=True, is_proven=True, reaches_goal=True),
            id="as good as the old parts, and up when they are down",
        ),
        pytest.param(
            -0.02,
            Decision(improves_blend=False, is_proven=False, reaches_goal=False),
            id="up when the old parts are down, but losing money",
        ),
    ],
)
def test_the_blend_improves_only_with_parts_that_pay(drift: float, expected: Decision) -> None:
    rng = np.random.default_rng(7)
    market = _monthly(0.008 + rng.normal(0.0, 0.04, len(_MONTHS)))
    # Up one month and down the next, or two and two: no luck on average.
    momentum_luck = np.resize([0.05, -0.05], len(_MONTHS))
    low_vol_luck = np.resize([0.05, 0.05, -0.05, -0.05], len(_MONTHS))
    old_parts = _history(
        0.7 * market + 0.004 + momentum_luck, 0.7 * market + 0.004 + low_vol_luck, market
    )

    extended = add_accounting_factors(
        old_parts,
        profitability=0.7 * market + drift - momentum_luck,
        value=0.7 * market + drift - low_vol_luck,
    )

    assert decide(extended) == expected
