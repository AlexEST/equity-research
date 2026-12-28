"""Backtester engine — the orchestrator for step 5c (5c-iii-C).

Composes everything built in 5a, 5b, 5c-i, 5c-ii, 5c-iii-A and
5c-iii-B into a single ``run(start, end, initial_capital)`` call:

1. ``get_rebalance_dates`` from 5b -> the schedule.
2. ``UniverseBuilder.get_universe(d, previous_universe)`` from 5a ->
   the cross-section of eligible securities.
3. ``signal_fn(date, universe) -> pd.Series`` -> the per-security
   factor scores. Injected so the engine is signal-agnostic.
4. ``PortfolioConstructor.construct(signal, as_of=..., held=...)`` from
   5c-i -> target weights.
5. ``TransactionCostModel.compute_period_costs(...)`` from 5c-ii ->
   spread + commission + borrow at the rebalance.
6. ``compute_holding_period`` from 5c-iii-A -> daily portfolio
   return + drifted weights between rebalances.
7. ``RiskFreeRateProvider.get_rates(start, end)`` + 5c-iii-B
   metrics -> excess returns, Sharpe, Sortino, drawdown.

The engine itself is thin: each block above already has its own
tests. The integration test in ``tests/backtester/test_engine.py``
drives a tiny synthetic run end-to-end and checks the wiring.

What's not in scope for 5c-iii-C: walk-forward / purged k-fold
validation (5d), reporting (5e), execution-lag implementation
beyond the t+0 close convention (Phase 2). The engine reads
``BacktestConfig.execution_lag_days`` and stores it on the result;
turning that knob into a real one-day shift in the trade-fill
timing comes in a follow-up.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Protocol

import pandas as pd
import polars as pl

from equity_research.backtester.costs import CostModelProtocol
from equity_research.backtester.rates import (
    RiskFreeRateProvider,
    daily_excess_returns,
    daily_rates,
)
from equity_research.backtester.results import BacktestResults
from equity_research.backtester.returns import (
    compute_holding_period,
    stitch_period_returns,
)
from equity_research.backtester.scheduling import (
    BacktestConfig,
    get_rebalance_dates,
)
from equity_research.logging import get_logger
from equity_research.portfolio.base import PortfolioConstructor
from equity_research.universe.rules import UniverseBuilder

_log = get_logger(__name__)

SignalFn = Callable[[date, set[int]], pd.Series]


class PricesReader(Protocol):
    """Subset of :class:`PricesStorage` the engine actually needs.

    Allows passing in adapters (e.g. cached / prefetched stores) that
    don't subclass ``PricesStorage`` but still answer ``read_security``.
    """

    def read_security(self, security_id: int) -> pl.DataFrame: ...


@dataclass(frozen=True)
class EngineDependencies:
    """The pluggable parts the engine composes.

    All fields are required; tests inject minimal in-memory
    implementations to keep the suite hermetic.
    """

    universe_builder: UniverseBuilder
    portfolio: PortfolioConstructor
    cost_model: CostModelProtocol
    rate_provider: RiskFreeRateProvider
    prices_storage: PricesReader
    signal_fn: SignalFn


class BacktestEngine:
    """Orchestrate one end-to-end backtest run."""

    def __init__(self, *, config: BacktestConfig, deps: EngineDependencies) -> None:
        self._cfg = config
        self._deps = deps

    def run(
        self,
        *,
        start: date,
        end: date,
        initial_capital: float = 1_000_000.0,
    ) -> BacktestResults:
        rebalance_dates = get_rebalance_dates(start, end, self._cfg.rebalance_frequency)
        if not rebalance_dates:
            return BacktestResults()

        rf_annual = self._deps.rate_provider.get_rates(start, end)
        portfolio_value = float(initial_capital)
        prev_universe: set[int] | None = None
        prev_weights = pd.Series(dtype="float64")

        period_returns: list[pd.Series] = []
        period_weights_history: list[pd.DataFrame] = []
        turnover_per_rebalance: dict[date, float] = {}
        costs_per_rebalance: dict[date, dict[str, float]] = {}
        portfolio_value_marks: dict[date, float] = {}

        for i, rebal_date in enumerate(rebalance_dates):
            universe = self._deps.universe_builder.get_universe(
                rebal_date, previous_universe=prev_universe
            )
            signal = self._deps.signal_fn(rebal_date, universe)
            target_weights = self._deps.portfolio.construct(
                signal, as_of=rebal_date, held=prev_weights.index
            )

            traded_ids = target_weights.index.union(prev_weights.index)
            prices_at_rebal = self._prices_at(rebal_date, traded_ids)

            period_days = (rebal_date - rebalance_dates[i - 1]).days if i > 0 else 0
            costs = self._deps.cost_model.compute_period_costs(
                old_weights=prev_weights,
                new_weights=target_weights,
                portfolio_value=portfolio_value,
                period_days=period_days,
                prices=prices_at_rebal,
                as_of=rebal_date,
            )
            portfolio_value = max(0.0, portfolio_value - costs["total"])
            costs_per_rebalance[rebal_date] = costs
            turnover_per_rebalance[rebal_date] = float(
                (target_weights.subtract(prev_weights, fill_value=0.0)).abs().sum()
            )
            portfolio_value_marks[rebal_date] = portfolio_value

            # Holding period: from rebal_date to either next rebalance or `end`.
            period_end = rebalance_dates[i + 1] if i + 1 < len(rebalance_dates) else end
            prices_window = self._prices_window(target_weights.index, rebal_date, period_end)
            if not prices_window.empty:
                returns_period, weights_period = compute_holding_period(
                    target_weights,
                    prices_window,
                    cash_rate_daily=daily_rates(rf_annual, prices_window.index),
                )
                period_returns.append(returns_period)
                period_weights_history.append(weights_period)
                # Carry the **drifted** weights at the end of the
                # period into the next iteration's cost calc. Using
                # the raw target weights here would understate
                # turnover (and therefore spread cost) on every
                # rebalance after the first — a subtle but
                # systematic bias that flatters net returns.
                prev_weights = weights_period.iloc[-1].astype("float64")
                # Compound the running NAV through the period so the
                # next rebalance's cost mark reflects actual equity,
                # not (initial_capital - cumulative_costs). Without
                # this, the equity curve resets to a near-flat line
                # at every rebalance, wiping all compounded growth.
                if not returns_period.empty:
                    portfolio_value = portfolio_value * float(
                        (1.0 + returns_period).prod()
                    )
            else:
                # No price data observed in the holding period: nothing
                # drifted, so the targets we just set are still the
                # canonical "previous" book.
                prev_weights = target_weights

            prev_universe = universe
            _log.info(
                "engine.rebalance",
                date=rebal_date.isoformat(),
                universe_size=len(universe),
                weights=len(target_weights),
                portfolio_value=portfolio_value,
            )

        stitched_gross = stitch_period_returns(period_returns)
        stitched_gross = stitched_gross.rename("portfolio_return_gross")

        equity_curve = self._equity_curve(
            stitched_gross,
            initial_capital=initial_capital,
            cost_marks=portfolio_value_marks,
        )

        # Net daily returns derived from the equity curve (which the
        # engine has already rebased to ``portfolio_value_marks`` at
        # every rebalance, capturing the cost drag). Using net for
        # the headline metrics is what makes cost sensitivity reruns
        # actually differ.
        #
        # First-day return is anchored to ``initial_capital`` so the
        # opening rebalance's cost is not lost from the compounded
        # series. Without this, ``(1+daily_net).prod() - 1`` differs
        # from ``equity_curve[-1]/initial_capital - 1`` by exactly
        # the first-day cost ratio.
        if not equity_curve.empty:
            daily_net = equity_curve.pct_change().rename("portfolio_return")
            daily_net.iloc[0] = float(equity_curve.iloc[0] / initial_capital - 1.0)
            daily_net = daily_net.fillna(0.0)
        else:
            daily_net = pd.Series(dtype="float64", name="portfolio_return")

        excess = (
            daily_excess_returns(daily_net, rf_annual)
            if not daily_net.empty
            else pd.Series(dtype="float64", name="excess_return")
        )

        weights_history_df = (
            pd.concat(period_weights_history) if period_weights_history else pd.DataFrame()
        )

        costs_df = pd.DataFrame.from_dict(costs_per_rebalance, orient="index")
        if not costs_df.empty:
            costs_df.index = pd.to_datetime(costs_df.index)

        return BacktestResults(
            # Net of costs — drives total_return / annualised /
            # Sharpe / Sortino so cost sensitivity reruns produce
            # genuinely different numbers.
            daily_total_returns=daily_net.astype("float64"),
            # Pre-cost series kept for transparency / decomposition.
            daily_gross_returns=stitched_gross.astype("float64"),
            daily_excess_returns=excess.astype("float64"),
            daily_portfolio_value=equity_curve,
            weights_history=weights_history_df,
            turnover_per_rebalance=pd.Series(turnover_per_rebalance, name="turnover"),
            costs_per_rebalance=costs_df,
        )

    # ----- internals -----

    def _prices_at(self, target_date: date, security_ids: pd.Index) -> pd.Series:
        """Latest close at or before ``target_date`` for each security."""
        if len(security_ids) == 0:
            return pd.Series(dtype="float64", name="close")
        out: dict[int, float] = {}
        for sid in security_ids:
            history = self._deps.prices_storage.read_security(int(sid))
            if history.is_empty():
                continue
            sliced = history.filter(history["date"] <= target_date).sort("date").tail(1)
            if sliced.is_empty():
                continue
            out[int(sid)] = float(sliced["adjusted_close"][0])
        return pd.Series(out, name="close", dtype="float64")

    def _prices_window(
        self,
        security_ids: pd.Index,
        period_start: date,
        period_end: date,
    ) -> pd.DataFrame:
        """Build a wide DataFrame indexed by date, columns = security_id."""
        if len(security_ids) == 0:
            return pd.DataFrame()
        frames: dict[int, pd.Series] = {}
        for sid in security_ids:
            history = self._deps.prices_storage.read_security(int(sid))
            if history.is_empty():
                continue
            sliced = history.filter(
                (history["date"] >= period_start) & (history["date"] <= period_end)
            )
            if sliced.is_empty():
                continue
            series = pd.Series(
                sliced["adjusted_close"].to_list(),
                index=pd.to_datetime(sliced["date"].to_list()),
                name=int(sid),
                dtype="float64",
            )
            frames[int(sid)] = series
        if not frames:
            return pd.DataFrame()
        wide = pd.DataFrame(frames)
        wide.columns.name = "security_id"
        return wide.sort_index()

    def _equity_curve(
        self,
        returns: pd.Series,
        *,
        initial_capital: float,
        cost_marks: dict[date, float],
    ) -> pd.Series:
        """Build the equity curve from gross daily returns, applying
        the cost mark on each rebalance date.

        ``cost_marks[d]`` is the portfolio value at the close of ``d``
        — the holding period that ends on ``d`` already compounded
        ``d``'s return into it — after the costs of the rebalance on
        ``d`` were deducted. We rebase the equity curve to that mark on
        each rebalance date so the cumulative effect of costs is
        visible in the line.
        """
        if returns.empty:
            return pd.Series(dtype="float64", name="portfolio_value")

        running = initial_capital
        values: list[float] = []
        for ts, ret in returns.items():
            ts_date = ts.date() if hasattr(ts, "date") else ts
            running = running * (1.0 + float(ret))
            # The mark already contains this day's return, so it
            # replaces the compounded value rather than being
            # compounded again. Applies on the very first day too, so
            # the opening cost is not lost from the curve.
            if ts_date in cost_marks:
                running = cost_marks[ts_date]
            values.append(running)
        return pd.Series(values, index=returns.index, name="portfolio_value", dtype="float64")


__all__ = ["BacktestEngine", "EngineDependencies", "SignalFn"]
