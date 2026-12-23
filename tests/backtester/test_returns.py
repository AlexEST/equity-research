"""Tests for :func:`compute_holding_period` and ``stitch_period_returns``.

Subset of the spec checks that fit at the returns-core layer (no RF,
no full-engine integration). The remaining items land in 5c-iii-B
(rates + metrics) and 5c-iii-C (engine integration).

Sealed here:

1. simple-return calculation per security (price ratio)
2. portfolio aggregation = weighted dot product
3. multi-period compounding via stitched returns
4. weight drift preserves the leg sums (long sums to ~original after
   one day of small returns)
5. delisting / dropping a security mid-period removes it from
   subsequent contributions
6. day 0 returns are 0
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from equity_research.backtester.returns import (
    compute_holding_period,
    stitch_period_returns,
)


def _prices(rows: dict[date, dict[int, float]]) -> pd.DataFrame:
    df = pd.DataFrame.from_dict(rows, orient="index")
    df.columns.name = "security_id"
    df.index.name = "date"
    return df.astype("float64").sort_index()


# 1 -----------------------------------------------------------------------


def test_single_security_return_matches_price_ratio() -> None:
    """Portfolio = one security at weight 1.0 -> daily return = price ratio - 1."""
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0},
            date(2024, 1, 3): {1: 105.0},
            date(2024, 1, 4): {1: 100.0},
        }
    )
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    returns, _ = compute_holding_period(weights, prices)
    assert returns.iloc[0] == 0.0
    assert returns.iloc[1] == pytest.approx(0.05)
    assert returns.iloc[2] == pytest.approx(-5.0 / 105.0)


# 2 -----------------------------------------------------------------------


def test_portfolio_aggregation_is_weighted_dot_product() -> None:
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0, 2: 50.0},
            date(2024, 1, 3): {1: 110.0, 2: 49.5},
        }
    )
    weights = pd.Series(
        [0.6, 0.4],
        index=pd.Index([1, 2], name="security_id"),
    )
    returns, _ = compute_holding_period(weights, prices)
    # r1 = 10%, r2 = -1%; portfolio = 0.6 * 0.10 + 0.4 * (-0.01) = 0.056
    assert returns.iloc[1] == pytest.approx(0.056)


# 3 -----------------------------------------------------------------------


def test_multi_period_compounding_via_stitch() -> None:
    """Two consecutive periods, each one trading-day long, compound
    to (1 + r1) * (1 + r2) - 1 over the stitched series."""
    prices_a = _prices(
        {
            date(2024, 1, 2): {1: 100.0},
            date(2024, 1, 3): {1: 110.0},
        }
    )
    prices_b = _prices(
        {
            date(2024, 1, 3): {1: 110.0},  # rebalance close shared with prev period
            date(2024, 1, 4): {1: 121.0},
        }
    )
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    r_a, _ = compute_holding_period(weights, prices_a)
    r_b, _ = compute_holding_period(weights, prices_b)
    stitched = stitch_period_returns([r_a, r_b])
    # Stitched: [0.0 (day0 of period A), 0.10, 0.10] — second period's
    # day-0 dropped to avoid the double-count, then 121/110 - 1 = 0.10.
    assert stitched.tolist() == [pytest.approx(0.0), pytest.approx(0.10), pytest.approx(0.10)]
    cumulative = (1.0 + stitched).prod() - 1.0
    assert cumulative == pytest.approx(0.21)  # 1.1 * 1.1 - 1


# 4 -----------------------------------------------------------------------


def test_weight_drift_preserves_long_only_sum() -> None:
    """A long-only portfolio's drifted weights still sum to ~1.0."""
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0, 2: 200.0, 3: 50.0},
            date(2024, 1, 3): {1: 102.0, 2: 198.0, 3: 51.5},
            date(2024, 1, 4): {1: 105.0, 2: 195.0, 3: 52.0},
        }
    )
    weights = pd.Series(
        [1 / 3, 1 / 3, 1 / 3],
        index=pd.Index([1, 2, 3], name="security_id"),
    )
    _, history = compute_holding_period(weights, prices)
    for d in prices.index:
        assert history.loc[d].sum() == pytest.approx(1.0)


def test_weight_drift_long_short_does_not_preserve_zero_net() -> None:
    """For a long-short book, weight drift between rebalances does
    *not* keep the net exposure at zero — the long and short legs
    move asymmetrically and the engine has to rebalance to restore
    market neutrality. This test pins that behaviour so a future
    "fix" doesn't accidentally re-impose normalisation that real
    engines don't do.
    """
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0, 2: 100.0},
            date(2024, 1, 3): {1: 105.0, 2: 100.0},  # long up, short flat
        }
    )
    weights = pd.Series([0.5, -0.5], index=pd.Index([1, 2], name="security_id"))
    _, history = compute_holding_period(weights, prices)
    # Day 1 net is positive because the long leg grew and the short
    # leg didn't; the gross exposure also no longer equals 1.0.
    net = history.loc[date(2024, 1, 3)].sum()
    assert net > 0.0
    assert net != pytest.approx(0.0)


# 5 -----------------------------------------------------------------------


def test_delisted_security_drops_from_subsequent_returns() -> None:
    """A column missing on a later date is treated as NaN -> 0 return,
    weight stays where it was. (The position is sold at the next
    rebalance; the returns layer just refuses to invent a price.)"""
    prices = pd.DataFrame(
        {
            1: [100.0, 105.0, 110.0],
            2: [100.0, np.nan, np.nan],  # security 2 stops trading after day 0
        },
        index=pd.Index(
            [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)],
            name="date",
        ),
    )
    weights = pd.Series(
        [0.5, 0.5],
        index=pd.Index([1, 2], name="security_id"),
    )
    returns, _ = compute_holding_period(weights, prices)
    # Day 1: r1 = 5%, r2 = NaN -> 0 (filled). Portfolio = 0.5 * 0.05 + 0.5 * 0 = 0.025.
    assert returns.iloc[1] == pytest.approx(0.025)


def test_missing_bar_mid_period_keeps_the_move_across_the_gap() -> None:
    """A held security with no bar on a day the panel has (halt, vendor
    gap) must still deliver its full price move once it trades again:
    100 -> (missing) -> 110 is +10% for the period, not 0%."""
    prices = pd.DataFrame(
        {
            1: [100.0, np.nan, 110.0],
            2: [50.0, 50.0, 50.0],  # keeps the middle date on the panel
        },
        index=pd.Index(
            [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)],
            name="date",
        ),
    )
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))

    returns, _ = compute_holding_period(weights, prices)

    assert (1.0 + returns).prod() - 1.0 == pytest.approx(0.10)


def test_security_outside_initial_weights_does_not_contribute() -> None:
    """A column with no entry in initial_weights is treated as 0 weight."""
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0, 2: 50.0},
            date(2024, 1, 3): {1: 110.0, 2: 60.0},
        }
    )
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    returns, _ = compute_holding_period(weights, prices)
    # Only security 1 contributes -> 10% return.
    assert returns.iloc[1] == pytest.approx(0.10)


# 6 -----------------------------------------------------------------------


def test_first_day_returns_zero_by_convention() -> None:
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0},
            date(2024, 1, 3): {1: 110.0},
        }
    )
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    returns, _ = compute_holding_period(weights, prices)
    assert returns.index[0] == date(2024, 1, 2)
    assert returns.iloc[0] == 0.0


# bonus -------------------------------------------------------------------


def test_empty_prices_returns_empty() -> None:
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    returns, history = compute_holding_period(
        weights,
        pd.DataFrame(),
    )
    assert returns.empty
    assert history.empty


def test_unsorted_prices_index_raises() -> None:
    prices = _prices(
        {
            date(2024, 1, 3): {1: 105.0},
            date(2024, 1, 2): {1: 100.0},
        }
    )
    # _prices already sorts; mock unsorted by reversing.
    prices_unsorted = prices.iloc[::-1]
    weights = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    with pytest.raises(ValueError, match="sorted ascending"):
        compute_holding_period(weights, prices_unsorted)


def test_stitch_empty_list_returns_empty_series() -> None:
    out = stitch_period_returns([])
    assert out.empty
    assert out.dtype == "float64"


def test_cash_rate_must_cover_every_price_date() -> None:
    """A rate series with holes would silently turn returns into NaN;
    the boundary refuses it instead."""
    prices = _prices(
        {
            date(2024, 1, 2): {1: 100.0},
            date(2024, 1, 3): {1: 101.0},
        }
    )
    weights = pd.Series([0.5], index=pd.Index([1], name="security_id"))
    partial_rate = pd.Series({date(2024, 1, 2): 0.0001})

    with pytest.raises(ValueError, match="cash_rate_daily"):
        compute_holding_period(weights, prices, cash_rate_daily=partial_rate)
