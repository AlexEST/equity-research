"""Tests for :class:`MCapTieredCostModel`.

Three invariants we want to seal:

1. Securities in higher mcap tiers pay the lower bps rate; the
   thresholds are inclusive.
2. Securities with no mcap data fall through to the conservative
   fallback rate.
3. Commission and borrow components match the flat-rate
   :class:`TransactionCostModel` exactly — the only thing the tiered
   model changes is the spread.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import pandas as pd
import pytest

from equity_research.backtester.costs import (
    MCapBpsTier,
    MCapTieredCostConfig,
    MCapTieredCostModel,
    TransactionCostConfig,
    TransactionCostModel,
)

_PORTFOLIO_VALUE = 1_000_000.0


def _three_position_change() -> tuple[pd.Series, pd.Series]:
    """Sets up a simple before/after where each of three securities
    is bought for 10% of NAV."""
    old = pd.Series({1: 0.0, 2: 0.0, 3: 0.0})
    new = pd.Series({1: 0.10, 2: 0.10, 3: 0.10})
    return old, new


def test_tiered_spread_picks_correct_tier_per_security() -> None:
    """Three positions, one in each of three tiers — spread cost
    should reflect each name's individual rate."""
    mcap_by_date_id = {
        date(2024, 6, 30): {
            1: 100e9,  # > $50B  -> 6 bps
            2: 5e9,    # $2B-$10B -> 20 bps
            3: 1.5e9,  # $1B-$2B  -> 30 bps
        }
    }

    def lookup(d: date, ids: Sequence[int]) -> dict[int, float]:
        return {int(sid): mcap_by_date_id[d][int(sid)] for sid in ids}

    model = MCapTieredCostModel(mcap_lookup=lookup)
    old, new = _three_position_change()
    prices = pd.Series({1: 100.0, 2: 50.0, 3: 20.0})

    costs = model.compute_period_costs(
        old_weights=old,
        new_weights=new,
        portfolio_value=_PORTFOLIO_VALUE,
        period_days=21,
        prices=prices,
        as_of=date(2024, 6, 30),
    )

    # Each position buys 10% of $1M = $100k, one side of a round trip.
    # Tier 1 ($100B): 6/2 bps -> $30. Tier 3 ($5B): 20/2 bps -> $100.
    # Tier 4 ($1.5B): 30/2 bps -> $150. Total spread = $280.
    assert costs["spread_impact"] == pytest.approx(30.0 + 100.0 + 150.0)


def test_open_then_close_costs_exactly_one_tier_round_trip() -> None:
    """Buying a $100B name and later selling it is one round trip at
    that name's tier rate (6 bps), not two."""

    def lookup(_d: date, ids: Sequence[int]) -> dict[int, float]:
        return {int(sid): 100e9 for sid in ids}

    model = MCapTieredCostModel(mcap_lookup=lookup)
    empty = pd.Series(dtype="float64")
    book = pd.Series({1: 1.0})
    prices = pd.Series({1: 100.0})

    opened = model.compute_period_costs(
        old_weights=empty,
        new_weights=book,
        portfolio_value=_PORTFOLIO_VALUE,
        period_days=21,
        prices=prices,
        as_of=date(2024, 6, 30),
    )
    closed = model.compute_period_costs(
        old_weights=book,
        new_weights=empty,
        portfolio_value=_PORTFOLIO_VALUE,
        period_days=21,
        prices=prices,
        as_of=date(2024, 7, 31),
    )

    assert opened["spread_impact"] + closed["spread_impact"] == pytest.approx(
        _PORTFOLIO_VALUE * 6.0 / 10_000.0
    )


def test_unknown_mcap_falls_through_to_fallback() -> None:
    """Securities the lookup doesn't know about pay the fallback rate
    — intentionally conservative so cost over-states rather than
    under-states during data gaps."""

    def lookup(_d: date, _ids: Sequence[int]) -> dict[int, float]:
        return {}  # nothing known

    model = MCapTieredCostModel(mcap_lookup=lookup)
    old = pd.Series({1: 0.0})
    new = pd.Series({1: 1.0})  # buy 100% of NAV
    prices = pd.Series({1: 50.0})

    costs = model.compute_period_costs(
        old_weights=old,
        new_weights=new,
        portfolio_value=_PORTFOLIO_VALUE,
        period_days=21,
        prices=prices,
        as_of=date(2024, 1, 31),
    )

    # Fallback default = 30 bps round trip; buying $1M is one side.
    assert costs["spread_impact"] == pytest.approx(_PORTFOLIO_VALUE * 30.0 / 2 / 10_000.0)


def test_commission_and_borrow_match_flat_model() -> None:
    """The tiered model only redefines spread; commission + borrow
    must produce identical numbers to the flat model on the same
    inputs."""

    def lookup(_d: date, ids: Sequence[int]) -> dict[int, float]:
        # Every position in the megacap tier -> 6 bps spread under
        # the tiered model. Doesn't matter for this test (we only
        # compare commission + borrow).
        return {int(sid): 200e9 for sid in ids}

    flat_cfg = TransactionCostConfig(cost_bps_round_trip=10.0)
    flat = TransactionCostModel(flat_cfg)
    tiered = MCapTieredCostModel(mcap_lookup=lookup)

    # Include a short position so borrow has something to do.
    old = pd.Series({1: 0.0, 2: 0.0})
    new = pd.Series({1: 0.5, 2: -0.5})
    prices = pd.Series({1: 100.0, 2: 50.0})

    flat_costs = flat.compute_period_costs(
        old_weights=old,
        new_weights=new,
        portfolio_value=_PORTFOLIO_VALUE,
        period_days=21,
        prices=prices,
    )
    tiered_costs = tiered.compute_period_costs(
        old_weights=old,
        new_weights=new,
        portfolio_value=_PORTFOLIO_VALUE,
        period_days=21,
        prices=prices,
        as_of=date(2024, 1, 31),
    )

    assert flat_costs["commission"] == tiered_costs["commission"]
    assert flat_costs["borrow"] == tiered_costs["borrow"]


def test_constructor_rejects_unsorted_tiers() -> None:
    """The lookup loop assumes tiers are sorted DESC by ``min_mcap``
    so the first match wins. Invalid orderings get rejected up front."""
    bad_cfg = MCapTieredCostConfig(
        tiers=(
            MCapBpsTier(min_mcap_usd=2e9, bps_round_trip=20.0),
            MCapBpsTier(min_mcap_usd=50e9, bps_round_trip=6.0),  # out of order
            MCapBpsTier(min_mcap_usd=0.0, bps_round_trip=30.0),
        ),
    )
    with pytest.raises(ValueError, match="DESC"):
        MCapTieredCostModel(bad_cfg, mcap_lookup=lambda _d, _ids: {})
