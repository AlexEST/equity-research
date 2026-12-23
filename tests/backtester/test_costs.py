"""Tests for :class:`TransactionCostModel`.

Per spec (9 required + a couple of internal sanity checks):

1. test_long_only_no_borrow
2. test_short_borrow_accrues
3. test_full_turnover_first_period
4. test_no_change_no_cost
5. test_liquidation
6. test_commission_minimum
7. test_commission_maximum
8. test_costs_always_positive
9. test_cost_scales_with_turnover
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from equity_research.backtester.costs import (
    TransactionCostConfig,
    TransactionCostModel,
)


def _equal_weights(ids: list[int], total: float) -> pd.Series:
    n = len(ids)
    return pd.Series(total / n, index=pd.Index(ids, name="security_id"))


def _prices(ids: list[int], price: float) -> pd.Series:
    return pd.Series(price, index=pd.Index(ids, name="security_id"))


# 1 -----------------------------------------------------------------------


def test_long_only_no_borrow() -> None:
    """A long-only portfolio has zero short notional, hence zero borrow."""
    model = TransactionCostModel()
    new_w = _equal_weights([1, 2, 3, 4, 5], total=1.0)
    old_w = pd.Series(dtype="float64", index=pd.Index([], name="security_id"))
    result = model.compute_period_costs(
        old_weights=old_w,
        new_weights=new_w,
        portfolio_value=1_000_000.0,
        period_days=21,
        prices=_prices([1, 2, 3, 4, 5], price=100.0),
    )
    assert result["borrow"] == 0.0
    assert result["spread_impact"] > 0.0  # initial open trades


# 2 -----------------------------------------------------------------------


def test_short_borrow_accrues() -> None:
    """Borrow cost = short_notional * annual_rate * period_days / 252."""
    cfg = TransactionCostConfig(short_borrow_bps_annual=50.0)
    model = TransactionCostModel(cfg)
    long_w = _equal_weights([1, 2], total=1.0)  # +0.5, +0.5
    short_w = _equal_weights([3, 4], total=-1.0)  # -0.5, -0.5
    new_w = pd.concat([long_w, short_w])
    pv = 1_000_000.0
    period_days = 21
    result = model.compute_period_costs(
        old_weights=new_w,  # no change so spread=0
        new_weights=new_w,
        portfolio_value=pv,
        period_days=period_days,
        prices=_prices([1, 2, 3, 4], price=100.0),
    )
    expected = 1.0 * pv * (50.0 / 10_000.0) * (period_days / 252.0)
    assert result["borrow"] == pytest.approx(expected)
    assert result["spread_impact"] == 0.0


# 3 -----------------------------------------------------------------------


def test_full_turnover_first_period() -> None:
    """Opening positions from cash: turnover equals gross exposure."""
    cfg = TransactionCostConfig(cost_bps_round_trip=10.0)
    model = TransactionCostModel(cfg)
    long_only = _equal_weights([1, 2, 3, 4, 5], total=1.0)
    pv = 500_000.0
    result = model.compute_period_costs(
        old_weights=pd.Series(dtype="float64", index=pd.Index([], name="security_id")),
        new_weights=long_only,
        portfolio_value=pv,
        period_days=21,
        prices=_prices([1, 2, 3, 4, 5], price=50.0),
    )
    # Buying 100% of NAV is one side of a round trip: half of 10 bps.
    expected_spread = 1.0 * pv * (10.0 / 2 / 10_000.0)
    assert result["spread_impact"] == pytest.approx(expected_spread)


# 4 -----------------------------------------------------------------------


def test_no_change_no_spread_cost() -> None:
    model = TransactionCostModel(TransactionCostConfig(short_borrow_bps_annual=0.0))
    weights = _equal_weights([1, 2, 3], total=1.0)
    result = model.compute_period_costs(
        old_weights=weights,
        new_weights=weights,
        portfolio_value=1_000_000.0,
        period_days=21,
        prices=_prices([1, 2, 3], price=100.0),
    )
    assert result["spread_impact"] == 0.0
    assert result["commission"] == 0.0
    assert result["borrow"] == 0.0
    assert result["total"] == 0.0


# 5 -----------------------------------------------------------------------


def test_liquidation_full_turnover_again() -> None:
    """Closing every position is the other side of the round trip and
    costs the same half-rate as opening them did."""
    model = TransactionCostModel()
    held = _equal_weights([1, 2, 3], total=1.0)
    empty = pd.Series(dtype="float64", index=pd.Index([], name="security_id"))
    pv = 500_000.0
    result = model.compute_period_costs(
        old_weights=held,
        new_weights=empty,
        portfolio_value=pv,
        period_days=21,
        prices=_prices([1, 2, 3], price=100.0),
    )
    expected_spread = 1.0 * pv * (10.0 / 2 / 10_000.0)
    assert result["spread_impact"] == pytest.approx(expected_spread)


@pytest.mark.parametrize("round_trip_bps", [10.0, 30.0])
def test_open_then_close_costs_exactly_one_round_trip(round_trip_bps: float) -> None:
    """Buying a book from cash and later selling it is one round trip,
    so the two legs together pay ``round_trip_bps`` on the notional —
    not twice that."""
    cfg = TransactionCostConfig(
        cost_bps_round_trip=round_trip_bps,
        short_borrow_bps_annual=0.0,
        commission_per_share=0.0,
        commission_minimum=0.0,
    )
    model = TransactionCostModel(cfg)
    book = _equal_weights([1, 2, 3, 4], total=1.0)
    empty = pd.Series(dtype="float64", index=pd.Index([], name="security_id"))
    prices = _prices([1, 2, 3, 4], price=100.0)
    pv = 1_000_000.0

    opened = model.compute_period_costs(
        old_weights=empty, new_weights=book, portfolio_value=pv, period_days=21, prices=prices
    )
    closed = model.compute_period_costs(
        old_weights=book, new_weights=empty, portfolio_value=pv, period_days=21, prices=prices
    )

    assert opened["spread_impact"] + closed["spread_impact"] == pytest.approx(
        pv * round_trip_bps / 10_000.0
    )


# 6 -----------------------------------------------------------------------


def test_commission_minimum_floors_small_trades() -> None:
    """A tiny trade (well below the 0.35 USD floor) pays the floor."""
    cfg = TransactionCostConfig(
        cost_bps_round_trip=0.0,  # isolate commission
        short_borrow_bps_annual=0.0,
        commission_per_share=0.0035,
        commission_minimum=0.35,
        commission_maximum_pct=100.0,  # don't trigger ceiling here
    )
    model = TransactionCostModel(cfg)
    pv = 100.0
    new_w = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    result = model.compute_period_costs(
        old_weights=pd.Series(dtype="float64", index=pd.Index([], name="security_id")),
        new_weights=new_w,
        portfolio_value=pv,
        period_days=21,
        prices=_prices([1], price=10.0),  # 10 shares -> raw = 0.035
    )
    assert result["commission"] == pytest.approx(0.35)


# 7 -----------------------------------------------------------------------


def test_commission_maximum_caps_at_pct_of_trade_value() -> None:
    """A trade so small that even the floor exceeds 1% of value is
    capped at 1% of value (the ceiling overrides the floor for the
    edge-case trade)."""
    cfg = TransactionCostConfig(
        cost_bps_round_trip=0.0,
        short_borrow_bps_annual=0.0,
        commission_per_share=0.0035,
        commission_minimum=0.35,
        commission_maximum_pct=1.0,  # ceiling = 1% of trade value
    )
    model = TransactionCostModel(cfg)
    pv = 10.0  # absurdly small portfolio
    # 100% trade = $10. floor 0.35 > 1% of 10 = 0.10 -> cap wins.
    new_w = pd.Series([1.0], index=pd.Index([1], name="security_id"))
    result = model.compute_period_costs(
        old_weights=pd.Series(dtype="float64", index=pd.Index([], name="security_id")),
        new_weights=new_w,
        portfolio_value=pv,
        period_days=21,
        prices=_prices([1], price=100.0),
    )
    assert result["commission"] == pytest.approx(0.10)


# 8 -----------------------------------------------------------------------


def test_costs_always_positive_random_portfolios() -> None:
    """Sanity: cost components are non-negative for any input."""
    rng = np.random.default_rng(42)
    model = TransactionCostModel()
    for _ in range(50):
        n = rng.integers(20, 100)
        ids = list(range(1, int(n) + 1))
        long_count = int(n // 10)
        short_count = int(n // 10)
        weights = np.concatenate(
            [
                np.full(long_count, 1.0 / long_count),
                np.full(short_count, -1.0 / short_count),
                np.zeros(int(n) - long_count - short_count),
            ]
        )
        rng.shuffle(weights)
        new_w = pd.Series(weights, index=pd.Index(ids, name="security_id"))
        rng.shuffle(weights)
        old_w = pd.Series(weights, index=pd.Index(ids, name="security_id"))
        prices = pd.Series(rng.uniform(5, 500, size=int(n)), index=new_w.index)
        result = model.compute_period_costs(
            old_weights=old_w,
            new_weights=new_w,
            portfolio_value=float(rng.uniform(1e5, 1e7)),
            period_days=int(rng.integers(1, 30)),
            prices=prices,
        )
        for component in ("spread_impact", "commission", "borrow", "total"):
            assert result[component] >= 0.0, f"{component} negative: {result}"


# 9 -----------------------------------------------------------------------


def test_cost_scales_linearly_with_turnover() -> None:
    """Doubling the trade size doubles the spread cost."""
    cfg = TransactionCostConfig(
        short_borrow_bps_annual=0.0,
        commission_per_share=0.0,
    )
    model = TransactionCostModel(cfg)
    base = _equal_weights([1, 2, 3, 4, 5], total=1.0)
    half = _equal_weights([1, 2, 3, 4, 5], total=0.5)
    pv = 1_000_000.0
    prices = _prices([1, 2, 3, 4, 5], price=100.0)

    one_x = model.compute_period_costs(
        old_weights=pd.Series(dtype="float64", index=pd.Index([], name="security_id")),
        new_weights=half,
        portfolio_value=pv,
        period_days=21,
        prices=prices,
    )
    two_x = model.compute_period_costs(
        old_weights=pd.Series(dtype="float64", index=pd.Index([], name="security_id")),
        new_weights=base,
        portfolio_value=pv,
        period_days=21,
        prices=prices,
    )
    assert two_x["spread_impact"] == pytest.approx(2.0 * one_x["spread_impact"])


# bonus -------------------------------------------------------------------


def test_missing_price_skips_commission_for_that_leg(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """If ``prices`` has no entry for a traded security_id, the
    commission for that leg is dropped with a warning rather than
    crashing the period."""
    cfg = TransactionCostConfig(cost_bps_round_trip=0.0, short_borrow_bps_annual=0.0)
    model = TransactionCostModel(cfg)
    new_w = _equal_weights([1, 2], total=1.0)
    prices = pd.Series([100.0], index=pd.Index([1], name="security_id"))  # missing 2
    with caplog.at_level("WARNING"):
        result = model.compute_period_costs(
            old_weights=pd.Series(dtype="float64", index=pd.Index([], name="security_id")),
            new_weights=new_w,
            portfolio_value=1_000_000.0,
            period_days=21,
            prices=prices,
        )
    assert any("costs.missing_price" in rec.getMessage() for rec in caplog.records)
    # Commission still computed for security_id=1.
    assert result["commission"] > 0.0
