"""Transaction-cost model (step 5c-ii).

Cost computation is deliberately separate from PnL: gross returns are
computed pure of frictions, and the engine subtracts ``total`` here to
get net returns. Both are reported separately so the user can see the
cost drag explicitly and run sensitivity on the bps knob.

Cost components (per period, per call):

* **spread_impact** — half the round-trip bps on every unit of traded
  notional ``sum(|new_weight - old_weight|)``. That sum counts the buy
  and the sell of a swap separately (selling 5% of A to buy 5% of B
  trades 10% of value), so opening a position and later closing it
  pays exactly one round trip.
* **commission** — per-share commission with a per-trade floor and a
  per-trade cap as a percentage of trade value (defaults match IB
  Pro retail: $0.0035 / share, $0.35 minimum, 1% of value cap).
* **borrow** — annualized rate on the **short notional only**,
  prorated by `period_days / 252`.

Defaults are sized for IB Pro retail on US large/mid-cap names. Tune
``cost_bps_round_trip`` if you target small-caps or use a less
liquid broker.

Out of scope (Phase 2 / explicit non-goals): per-stock spread
estimates, market-impact models (Almgren-Chriss etc), tax modelling,
partial-fill modelling, volume-tier commission discounts, FX costs.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

import pandas as pd

from equity_research.logging import get_logger

_log = get_logger(__name__)

_BPS_PER_UNIT = 10_000.0
_TRADING_DAYS_PER_YEAR = 252.0
_PCT_PER_UNIT = 100.0
_TRADES_PER_ROUND_TRIP = 2.0


def _one_way_rate(bps_round_trip: float) -> float:
    """Fraction of traded notional paid on a single buy or sell.

    Traded notional ``sum(|new - old|)`` counts the buy and the sell of
    a round trip separately, so each of them pays half the round-trip
    rate; together they pay it once.
    """
    return bps_round_trip / _TRADES_PER_ROUND_TRIP / _BPS_PER_UNIT


@dataclass(frozen=True, slots=True)
class TransactionCostConfig:
    """Knobs for :class:`TransactionCostModel`.

    Defaults: IB Pro retail on US large/mid cap.
    """

    cost_bps_round_trip: float = 10.0  # combined spread + impact
    short_borrow_bps_annual: float = 50.0
    commission_per_share: float = 0.0035
    commission_minimum: float = 0.35  # USD per trade floor
    commission_maximum_pct: float = 1.0  # ceiling: % of trade value


class TransactionCostModel:
    """Period cost computation.

    The model is stateless; one instance can be reused across an
    entire backtest. Per-period inputs come in via
    :meth:`compute_period_costs`.
    """

    def __init__(self, config: TransactionCostConfig | None = None) -> None:
        self._cfg = config or TransactionCostConfig()

    @property
    def config(self) -> TransactionCostConfig:
        return self._cfg

    def compute_period_costs(
        self,
        *,
        old_weights: pd.Series,
        new_weights: pd.Series,
        portfolio_value: float,
        period_days: int,
        prices: pd.Series,
        as_of: date | None = None,  # noqa: ARG002 — kept for protocol parity
    ) -> dict[str, float]:
        """Return ``{spread_impact, commission, borrow, total}`` in USD.

        ``old_weights`` and ``new_weights`` are indexed by
        ``security_id``; missing entries on either side are treated as
        zero (positions entering or leaving the portfolio).

        ``as_of`` is accepted but ignored: the flat-bps spread does
        not depend on date or per-security mcap. The parameter is in
        the signature so :class:`MCapTieredCostModel` can drop in via
        the :class:`CostModelProtocol`.
        """
        all_ids = old_weights.index.union(new_weights.index)
        old = old_weights.reindex(all_ids, fill_value=0.0)
        new = new_weights.reindex(all_ids, fill_value=0.0)
        changes = (new - old).astype("float64")

        spread = self._spread_impact(changes, portfolio_value=portfolio_value)
        commission = self._commission(changes, portfolio_value=portfolio_value, prices=prices)
        borrow = self._borrow(new, portfolio_value=portfolio_value, period_days=period_days)
        total = spread + commission + borrow

        return {
            "spread_impact": spread,
            "commission": commission,
            "borrow": borrow,
            "total": total,
        }

    # ----- internals -----

    def _spread_impact(self, changes: pd.Series, *, portfolio_value: float) -> float:
        traded_notional = float(changes.abs().sum())
        return traded_notional * portfolio_value * _one_way_rate(self._cfg.cost_bps_round_trip)

    def _borrow(
        self,
        new_weights: pd.Series,
        *,
        portfolio_value: float,
        period_days: int,
    ) -> float:
        short_only = new_weights[new_weights < 0]
        short_notional = float(short_only.abs().sum()) * portfolio_value
        annual_rate = self._cfg.short_borrow_bps_annual / _BPS_PER_UNIT
        return short_notional * annual_rate * (period_days / _TRADING_DAYS_PER_YEAR)

    def _commission(
        self,
        changes: pd.Series,
        *,
        portfolio_value: float,
        prices: pd.Series,
    ) -> float:
        total = 0.0
        for sid, change in changes.items():
            change_f = float(change)
            if change_f == 0.0:
                continue
            price = prices.get(sid)
            if price is None or pd.isna(price) or price <= 0.0:
                _log.warning(
                    "costs.missing_price",
                    security_id=int(sid) if hasattr(sid, "__int__") else sid,
                )
                continue
            trade_value = abs(change_f) * portfolio_value
            shares = trade_value / float(price)
            raw = shares * self._cfg.commission_per_share
            commission = max(raw, self._cfg.commission_minimum)
            cap = trade_value * self._cfg.commission_maximum_pct / _PCT_PER_UNIT
            commission = min(commission, cap)
            total += commission
        return total


class CostModelProtocol(Protocol):
    """Minimal contract the engine uses to compute period costs.

    Both :class:`TransactionCostModel` (flat bps) and
    :class:`MCapTieredCostModel` (variable bps by issuer size)
    satisfy it. The engine doesn't care which one it gets.
    """

    def compute_period_costs(
        self,
        *,
        old_weights: pd.Series,
        new_weights: pd.Series,
        portfolio_value: float,
        period_days: int,
        prices: pd.Series,
        as_of: date | None = ...,
    ) -> dict[str, float]: ...


# ----- mcap-tiered cost model --------------------------------------------


# A mcap lookup callable: given ``as_of`` and a list of security_ids,
# return ``{security_id: mcap_usd}`` for every id that has a known
# mcap. Missing ids fall back to the largest-tier rate (see the model
# docstring for the rationale).
MCapLookup = Callable[[date, Sequence[int]], dict[int, float]]


@dataclass(frozen=True, slots=True)
class MCapBpsTier:
    """One row of the mcap-tier table.

    ``min_mcap_usd`` is the lower bound (inclusive); the highest tier
    has no upper bound, the lowest tier is the catch-all (any name
    below the next tier's bound — or with unknown mcap — pays this
    rate).
    """

    min_mcap_usd: float
    bps_round_trip: float


def _default_mcap_tiers() -> tuple[MCapBpsTier, ...]:
    """Conservative-retail-broker tier table per user spec 2026-05-14.

    Higher mcap = lower spread. Half-spread numbers from the spec
    are doubled here because tiers are quoted as **round-trip**
    numbers; each individual buy or sell pays half of it (see
    :func:`_one_way_rate`).
    """
    return (
        MCapBpsTier(min_mcap_usd=50_000_000_000.0, bps_round_trip=6.0),   # > $50B
        MCapBpsTier(min_mcap_usd=10_000_000_000.0, bps_round_trip=10.0),  # $10B-$50B
        MCapBpsTier(min_mcap_usd=2_000_000_000.0, bps_round_trip=20.0),   # $2B-$10B
        MCapBpsTier(min_mcap_usd=0.0, bps_round_trip=30.0),               # below $2B
    )


@dataclass(frozen=True, slots=True)
class MCapTieredCostConfig:
    """Knobs for :class:`MCapTieredCostModel`.

    ``tiers`` must be sorted by ``min_mcap_usd`` descending — the
    constructor of the cost model checks this. ``fallback_bps`` is the
    rate applied to securities with no mcap data (mcap panel missed
    them) and is intentionally pessimistic so the cost model errs
    toward over-stating drag on data gaps.
    """

    tiers: tuple[MCapBpsTier, ...] = field(default_factory=_default_mcap_tiers)
    short_borrow_bps_annual: float = 50.0
    commission_per_share: float = 0.0035
    commission_minimum: float = 0.35
    commission_maximum_pct: float = 1.0
    fallback_bps_round_trip: float = 30.0


class MCapTieredCostModel:
    """Variable-bps spread by issuer market cap.

    The spread component is the sum across traded positions of
    ``|delta_weight| * portfolio_value * bps_for(security_id) / 2 / 10_000``
    where ``bps_for`` consults the mcap lookup and assigns the
    round-trip bps rate of the tier the security falls into on the
    rebalance date (halved because each trade is one side of a trip).

    Commission and borrow components are identical to
    :class:`TransactionCostModel` — they don't depend on mcap.

    Why tier on mcap rather than ADV: real-world spread is closer to
    a function of ADV and average trade size, but ADV is what we
    already filter on in the universe (>= $5M) and mcap is what an
    investor sizes positions by. Tier'ing on mcap is the standard
    academic approach (Frazzini, Israel, Moskowitz 2018) and gives
    a cleanly comparable number when discussing factor capacity by
    market segment.
    """

    def __init__(
        self,
        config: MCapTieredCostConfig | None = None,
        *,
        mcap_lookup: MCapLookup,
    ) -> None:
        cfg = config or MCapTieredCostConfig()
        # Validate tier order: descending by mcap threshold so the
        # lookup short-circuits on the first matching tier.
        sorted_tiers = sorted(cfg.tiers, key=lambda t: t.min_mcap_usd, reverse=True)
        if list(sorted_tiers) != list(cfg.tiers):
            raise ValueError(
                "MCapTieredCostConfig.tiers must be sorted by "
                "min_mcap_usd DESC; got "
                f"{[t.min_mcap_usd for t in cfg.tiers]!r}"
            )
        self._cfg = cfg
        self._mcap_lookup = mcap_lookup

    @property
    def config(self) -> MCapTieredCostConfig:
        return self._cfg

    def compute_period_costs(
        self,
        *,
        old_weights: pd.Series,
        new_weights: pd.Series,
        portfolio_value: float,
        period_days: int,
        prices: pd.Series,
        as_of: date | None = None,
    ) -> dict[str, float]:
        if as_of is None:
            raise ValueError(
                "MCapTieredCostModel.compute_period_costs requires as_of"
            )
        all_ids = old_weights.index.union(new_weights.index)
        old = old_weights.reindex(all_ids, fill_value=0.0)
        new = new_weights.reindex(all_ids, fill_value=0.0)
        changes = (new - old).astype("float64")

        mcap_by_id = self._mcap_lookup(as_of, [int(sid) for sid in changes.index])
        spread = self._spread_impact(
            changes, portfolio_value=portfolio_value, mcap_by_id=mcap_by_id
        )
        commission = self._commission(
            changes, portfolio_value=portfolio_value, prices=prices
        )
        borrow = self._borrow(
            new, portfolio_value=portfolio_value, period_days=period_days
        )
        total = spread + commission + borrow
        return {
            "spread_impact": spread,
            "commission": commission,
            "borrow": borrow,
            "total": total,
        }

    # ----- internals -----

    def _bps_for(self, mcap: float | None) -> float:
        """Return the round-trip bps for a security with the given mcap.

        Falls back to ``fallback_bps_round_trip`` when ``mcap`` is
        ``None`` — i.e., when the mcap panel didn't have a value for
        that security on the rebalance date (most often because EDGAR
        shares_outstanding hadn't been filed yet).
        """
        if mcap is None or math.isnan(mcap) or mcap <= 0.0:
            return self._cfg.fallback_bps_round_trip
        for tier in self._cfg.tiers:
            if mcap >= tier.min_mcap_usd:
                return tier.bps_round_trip
        return self._cfg.fallback_bps_round_trip

    def _spread_impact(
        self,
        changes: pd.Series,
        *,
        portfolio_value: float,
        mcap_by_id: dict[int, float],
    ) -> float:
        total = 0.0
        for sid, change in changes.items():
            change_f = float(change)
            if change_f == 0.0:
                continue
            mcap = mcap_by_id.get(int(sid))
            total += abs(change_f) * portfolio_value * _one_way_rate(self._bps_for(mcap))
        return total

    def _borrow(
        self,
        new_weights: pd.Series,
        *,
        portfolio_value: float,
        period_days: int,
    ) -> float:
        short_only = new_weights[new_weights < 0]
        short_notional = float(short_only.abs().sum()) * portfolio_value
        annual_rate = self._cfg.short_borrow_bps_annual / _BPS_PER_UNIT
        return short_notional * annual_rate * (period_days / _TRADING_DAYS_PER_YEAR)

    def _commission(
        self,
        changes: pd.Series,
        *,
        portfolio_value: float,
        prices: pd.Series,
    ) -> float:
        total = 0.0
        for sid, change in changes.items():
            change_f = float(change)
            if change_f == 0.0:
                continue
            price = prices.get(sid)
            if price is None or pd.isna(price) or price <= 0.0:
                _log.warning(
                    "costs.missing_price",
                    security_id=int(sid) if hasattr(sid, "__int__") else sid,
                )
                continue
            trade_value = abs(change_f) * portfolio_value
            shares = trade_value / float(price)
            raw = shares * self._cfg.commission_per_share
            commission = max(raw, self._cfg.commission_minimum)
            cap = trade_value * self._cfg.commission_maximum_pct / _PCT_PER_UNIT
            commission = min(commission, cap)
            total += commission
        return total


__all__ = [
    "CostModelProtocol",
    "MCapBpsTier",
    "MCapLookup",
    "MCapTieredCostConfig",
    "MCapTieredCostModel",
    "TransactionCostConfig",
    "TransactionCostModel",
]
