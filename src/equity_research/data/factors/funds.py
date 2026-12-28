"""Returns of real funds from price files that are kept by hand.

Fund companies forbid programs to copy prices from their sites, so these
come from the owner's broker, data subscription and fund reports, and are
saved as ``<symbol>.csv`` with the columns ``month`` (2026-11), ``close`` (the last price of the month) and
``distribution`` (paid out per share within the month, 0 if nothing).
The prices are licensed to the owner and stay out of git.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def read_fund_returns(funds_dir: Path, symbol: str) -> pd.Series:
    """Monthly total return (decimal) of one fund, dated at month-end."""
    path = funds_dir / f"{symbol}.csv"
    prices = pd.read_csv(path, index_col="month", parse_dates=True)
    prices.index = pd.DatetimeIndex(prices.index) + pd.offsets.MonthEnd(0)
    _refuse_broken(prices, path)
    worth = prices["close"] + prices["distribution"]
    return (worth / prices["close"].shift(1) - 1.0).iloc[1:].rename(symbol)


def _refuse_broken(prices: pd.DataFrame, path: Path) -> None:
    every_month = pd.date_range(prices.index[0], periods=len(prices), freq="ME")
    if not prices.index.equals(every_month):
        raise ValueError(f"{path}: the months are not consecutive")
    if not (prices["close"] > 0.0).all():
        raise ValueError(f"{path}: every price must be above zero")
    if not (prices["distribution"] >= 0.0).all():
        raise ValueError(f"{path}: every distribution must be a number, 0 if nothing was paid")


__all__ = ["read_fund_returns"]
