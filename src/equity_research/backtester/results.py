"""BacktestResults dataclass + risk/return metrics (step 5c-iii-B-2).

The engine (5c-iii-C) builds the time-series fields here and the
properties on this class do the metric computation lazily. Defining
them as ``@property`` rather than precomputed fields keeps the
construction site small and lets the user re-run any metric after
modifying the underlying series (e.g. rebasing the equity curve).

Conventions:

* Returns are simple (not log) and daily.
* ``daily_excess_returns`` is already net of the risk-free overlay;
  Sharpe and Sortino read from it directly.
* ``daily_total_returns`` is gross of costs by default; if the
  caller wants the cost-adjusted equity curve, the engine supplies
  ``daily_portfolio_value`` directly.
* The series are daily and annualised by :data:`TRADING_DAYS_PER_YEAR`
  (252), unless ``periods_per_year`` says otherwise: published factor
  portfolios with a long history come as monthly returns.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt

import pandas as pd

from equity_research.backtester.rates import TRADING_DAYS_PER_YEAR

_COST_COLUMNS = ("spread_impact", "commission", "borrow", "total")
_MIN_SAMPLE_FOR_STD = 2  # ddof=1 needs >= 2 observations


@dataclass(frozen=True)
class BacktestResults:
    """All-in-one backtest output.

    Time series (all aligned by trading date):

    * ``daily_total_returns`` — portfolio simple return per day, gross
      of transaction costs.
    * ``daily_gross_returns`` — alias for clarity in reports;
      identical to ``daily_total_returns`` (kept as a separate
      field so net-of-cost variants can be added without breaking
      consumers).
    * ``daily_excess_returns`` — gross daily returns minus the daily-
      converted risk-free rate.
    * ``daily_portfolio_value`` — equity curve, net of transaction
      costs deducted at each rebalance.

    Per-rebalance metadata:

    * ``weights_history`` — DataFrame (one row per trading day) of
      drifted weights; one column per security_id.
    * ``turnover_per_rebalance`` — Series indexed by rebalance date,
      traded notional as a fraction of NAV, buys and sells both
      counted (sum of |new - old|; a full book swap is 2.0).
    * ``costs_per_rebalance`` — DataFrame indexed by rebalance date
      with columns ``spread_impact``, ``commission``, ``borrow``,
      ``total``.

    Computed metrics are properties; computing them requires no
    external state, only the fields above.
    """

    daily_total_returns: pd.Series = field(default_factory=lambda: pd.Series(dtype="float64"))
    daily_gross_returns: pd.Series = field(default_factory=lambda: pd.Series(dtype="float64"))
    daily_excess_returns: pd.Series = field(default_factory=lambda: pd.Series(dtype="float64"))
    daily_portfolio_value: pd.Series = field(default_factory=lambda: pd.Series(dtype="float64"))
    weights_history: pd.DataFrame = field(default_factory=pd.DataFrame)
    turnover_per_rebalance: pd.Series = field(default_factory=lambda: pd.Series(dtype="float64"))
    costs_per_rebalance: pd.DataFrame = field(default_factory=pd.DataFrame)
    periods_per_year: float = TRADING_DAYS_PER_YEAR

    # ----- return / risk metrics -----

    @property
    def total_return(self) -> float:
        if self.daily_total_returns.empty:
            return 0.0
        compound: float = (1.0 + self.daily_total_returns).prod()
        return float(compound - 1.0)

    @property
    def annualized_return(self) -> float:
        n_days = len(self.daily_total_returns)
        if n_days <= 1:
            return 0.0
        years = n_days / self.periods_per_year
        if years <= 0.0:
            return 0.0
        compound: float = (1.0 + self.daily_total_returns).prod()
        if compound <= 0.0:
            return 0.0
        return float(compound ** (1.0 / years) - 1.0)

    @property
    def annualized_volatility(self) -> float:
        if len(self.daily_total_returns) < _MIN_SAMPLE_FOR_STD:
            return 0.0
        return float(self.daily_total_returns.std(ddof=1) * sqrt(self.periods_per_year))

    @property
    def sharpe_ratio(self) -> float:
        excess = self.daily_excess_returns
        if len(excess) < _MIN_SAMPLE_FOR_STD:
            return 0.0
        std = float(excess.std(ddof=1))
        if std == 0.0:
            return 0.0
        return float(excess.mean()) / std * sqrt(self.periods_per_year)

    @property
    def sortino_ratio(self) -> float:
        excess = self.daily_excess_returns
        if len(excess) < _MIN_SAMPLE_FOR_STD:
            return 0.0
        downside = excess[excess < 0.0]
        if len(downside) < _MIN_SAMPLE_FOR_STD:
            return 0.0
        downside_std = float(downside.std(ddof=1))
        if downside_std == 0.0:
            return 0.0
        return float(excess.mean()) / downside_std * sqrt(self.periods_per_year)

    @property
    def max_drawdown(self) -> float:
        if self.daily_portfolio_value.empty:
            return 0.0
        v = self.daily_portfolio_value
        peak = v.cummax()
        drawdown = (v - peak) / peak
        return float(drawdown.min())

    @property
    def calmar_ratio(self) -> float:
        mdd = self.max_drawdown
        if mdd == 0.0:
            return 0.0
        return self.annualized_return / abs(mdd)

    # ----- cost analysis -----

    @property
    def total_costs(self) -> float:
        if self.costs_per_rebalance.empty or "total" not in self.costs_per_rebalance.columns:
            return 0.0
        return float(self.costs_per_rebalance["total"].sum())

    @property
    def cost_breakdown(self) -> dict[str, float]:
        if self.costs_per_rebalance.empty:
            return dict.fromkeys(_COST_COLUMNS, 0.0)
        return {
            col: float(self.costs_per_rebalance[col].sum())
            for col in _COST_COLUMNS
            if col in self.costs_per_rebalance.columns
        }

    @property
    def average_turnover_annual(self) -> float:
        if self.turnover_per_rebalance.empty or self.daily_total_returns.empty:
            return 0.0
        n_days = len(self.daily_total_returns)
        if n_days == 0:
            return 0.0
        rebalances_per_year = len(self.turnover_per_rebalance) * self.periods_per_year / n_days
        return float(self.turnover_per_rebalance.mean()) * rebalances_per_year

    # ----- presentation -----

    def summary(self) -> str:
        """Multi-line human-readable summary suitable for stdout."""
        return (
            "Backtest summary\n"
            f"  Total return:         {self.total_return:+.2%}\n"
            f"  Annualized return:    {self.annualized_return:+.2%}\n"
            f"  Annualized vol:       {self.annualized_volatility:.2%}\n"
            f"  Sharpe ratio:         {self.sharpe_ratio:.2f}\n"
            f"  Sortino ratio:        {self.sortino_ratio:.2f}\n"
            f"  Max drawdown:         {self.max_drawdown:.2%}\n"
            f"  Calmar ratio:         {self.calmar_ratio:.2f}\n"
            f"  Total costs:          {self.total_costs:,.2f}\n"
            f"  Avg annual turnover:  {self.average_turnover_annual:.2%}\n"
        )


__all__ = ["BacktestResults"]
