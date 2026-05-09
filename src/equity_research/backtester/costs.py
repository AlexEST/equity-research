"""Transaction-cost model (step 5c-ii).

Cost computation is deliberately separate from PnL: gross returns are
computed pure of frictions, and the engine subtracts ``total`` here to
get net returns. Both are reported separately so the user can see the
cost drag explicitly and run sensitivity on the bps knob.

Cost components (per period, per call):

* **spread_impact** — round-trip bps applied to one-sided turnover.
  Turnover = sum of |new_weight - old_weight| (so a 5% rebalance is
  5% of value traded, **not** 10%).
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

from dataclasses import dataclass

import pandas as pd

from equity_research.logging import get_logger

_log = get_logger(__name__)

_BPS_PER_UNIT = 10_000.0
_TRADING_DAYS_PER_YEAR = 252.0
_PCT_PER_UNIT = 100.0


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
    ) -> dict[str, float]:
        """Return ``{spread_impact, commission, borrow, total}`` in USD.

        ``old_weights`` and ``new_weights`` are indexed by
        ``security_id``; missing entries on either side are treated as
        zero (positions entering or leaving the portfolio).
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
        turnover = float(changes.abs().sum())
        rate = self._cfg.cost_bps_round_trip / _BPS_PER_UNIT
        return turnover * portfolio_value * rate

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


__all__ = ["TransactionCostConfig", "TransactionCostModel"]
