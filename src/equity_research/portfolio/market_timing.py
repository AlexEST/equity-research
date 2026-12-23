"""Market timing: how much of a portfolio to hold and how much to keep
in T-bills, decided from the market's own past returns.

Two rules, both with parameters taken from the literature rather than
fitted here:

* :func:`trend_exposure` — fully invested while the market closes the
  month above its moving average, otherwise out (Faber 2007 uses ten
  month-ends).
* :func:`vol_target_exposure` — exposure = target / recent volatility,
  capped at 1.0, so that the portfolio never borrows, unless the caller
  allows more (Moreira & Muir 2017 measure volatility over the previous
  month).

A rule looks only at returns up to and including its decision day.
:func:`fill_next_session` moves each decision to the next session's
close, where it could actually be traded, and :func:`time_portfolio`
applies the filled exposures to any daily return stream.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from math import sqrt

import pandas as pd

from equity_research.backtester.costs import one_way_rate
from equity_research.backtester.rates import TRADING_DAYS_PER_YEAR

_FULLY_INVESTED = 1.0


@dataclass(frozen=True, slots=True)
class TimedPortfolio:
    """Daily net returns, and the share of NAV at risk going into each day."""

    returns: pd.Series
    exposure: pd.Series


def trend_exposure(
    market_returns: pd.Series, month_ends: Sequence[date], *, months: int
) -> pd.Series:
    """1.0 at each month-end where the market's total-return index is
    above the mean of its last ``months`` month-ends, else 0.0."""
    index_level = (1.0 + market_returns).cumprod()
    level = index_level[index_level.index.isin(pd.DatetimeIndex(month_ends))]
    average = level.rolling(months).mean().dropna()
    return (level.loc[average.index] > average).astype("float64").rename("exposure")


def vol_target_exposure(
    market_returns: pd.Series,
    month_ends: Sequence[date],
    *,
    annual_vol_target: float,
    lookback_days: int,
    max_exposure: float = _FULLY_INVESTED,
) -> pd.Series:
    """``annual_vol_target`` over the market's volatility across the last
    ``lookback_days`` sessions, capped at ``max_exposure``."""
    recent_vol = market_returns.rolling(lookback_days).std(ddof=1) * sqrt(TRADING_DAYS_PER_YEAR)
    at_month_ends = recent_vol[recent_vol.index.isin(pd.DatetimeIndex(month_ends))].dropna()
    return (annual_vol_target / at_month_ends).clip(upper=max_exposure).rename("exposure")


def fill_next_session(decisions: pd.Series, sessions: pd.DatetimeIndex) -> pd.Series:
    """Re-date each decision to the session after it. A decision made on
    the last known session cannot be filled yet and is dropped."""
    fill_positions = sessions.get_indexer(pd.DatetimeIndex(decisions.index)) + 1
    can_fill = fill_positions < len(sessions)
    return pd.Series(
        decisions.to_numpy()[can_fill],
        index=sessions[fill_positions[can_fill]],
        name="exposure",
        dtype="float64",
    )


def time_portfolio(
    returns: pd.Series,
    fills: pd.Series,
    cash_rate_daily: pd.Series,
    *,
    round_trip_bps: float,
) -> TimedPortfolio:
    """Hold ``returns`` at the filled exposure and T-bills with the rest
    (above 1.0 the difference is borrowed at the T-bill rate).

    ``fills`` maps a session to the exposure traded at its close, so it
    earns from the following session. Between fills the split drifts.
    Each trade pays the one-way spread on the notional that moves. The
    portfolio starts at the last exposure filled before its first day.
    """
    filled_before_start = fills.loc[fills.index < returns.index[0]]
    if filled_before_start.empty:
        raise ValueError(f"no exposure was filled before {returns.index[0].date()}")
    cost_rate = one_way_rate(round_trip_bps)
    exposure = float(filled_before_start.iloc[-1])

    net_returns: list[float] = []
    exposures: list[float] = []
    for day, asset_return, cash_return in zip(
        returns.index, returns, cash_rate_daily.loc[returns.index], strict=True
    ):
        exposures.append(exposure)
        at_risk = exposure * (1.0 + asset_return)
        nav = at_risk + (1.0 - exposure) * (1.0 + cash_return)
        exposure = at_risk / nav
        if day in fills.index:
            target = float(fills.loc[day])
            nav *= 1.0 - abs(target - exposure) * cost_rate
            exposure = target
        net_returns.append(nav - 1.0)

    return TimedPortfolio(
        returns=pd.Series(net_returns, index=returns.index, name="timed_return"),
        exposure=pd.Series(exposures, index=returns.index, name="exposure"),
    )


__all__ = [
    "TimedPortfolio",
    "fill_next_session",
    "time_portfolio",
    "trend_exposure",
    "vol_target_exposure",
]
