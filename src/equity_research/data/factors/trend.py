"""Trend following across markets, and what a fund would keep of it.

AQR publishes the monthly factor of Moskowitz, Ooi and Pedersen (2012),
"Time Series Momentum", kept up to date since January 1985: long the
futures that rose over the last twelve months, short those that fell,
across stock indexes, bonds, currencies and commodities. The factor is a
return over T-bills before trading costs and fees, and AQR rebuilds its
whole history with every update. :func:`after_fund_fees` takes off what a
hedge fund charges.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx
import pandas as pd

from equity_research.data.factors.workbook import read_sheet

_URL = (
    "https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/"
    "Time-Series-Momentum-Factors-Monthly.xlsx"
)
_SHEET = "TSMOM Factors"
_DATE, _ALL_ASSETS = "A", "B"
_ALL_ASSETS_HEADER = "TSMOM"
_EXCEL_DAY_ZERO = pd.Timestamp("1899-12-30")
_MONTHS_PER_YEAR = 12
_TIMEOUT_SECONDS = 60.0
_NAME = "trend_excess"
_CACHE_FILE = "trend_excess_monthly.parquet"


@dataclass(frozen=True, slots=True)
class FundFees:
    """A yearly fee on the money managed and a share of the gains."""

    management_per_year: float
    performance_share: float


def fetch_trend_excess_monthly(cache_dir: Path) -> pd.Series:
    """The factor over all assets (decimal), dated at month-end."""
    cache_path = cache_dir / _CACHE_FILE
    if not cache_path.exists():
        response = httpx.get(_URL, timeout=_TIMEOUT_SECONDS, follow_redirects=True)
        response.raise_for_status()
        cache_dir.mkdir(parents=True, exist_ok=True)
        _parse(response.content).to_frame().to_parquet(cache_path)
    return pd.read_parquet(cache_path)[_NAME]


def _parse(content: bytes) -> pd.Series:
    rows = read_sheet(content, _SHEET)
    header = next(i for i, row in enumerate(rows) if row.get(_ALL_ASSETS) == _ALL_ASSETS_HEADER)
    months = [row for row in rows[header + 1 :] if row.get(_ALL_ASSETS)]
    days = _EXCEL_DAY_ZERO + pd.to_timedelta([int(row[_DATE]) for row in months], unit="D")
    return pd.Series(
        [float(row[_ALL_ASSETS]) for row in months],
        index=pd.DatetimeIndex(days) + pd.offsets.MonthEnd(0),
        name=_NAME,
    )


def after_fund_fees(returns: pd.Series, fees: FundFees) -> pd.Series:
    """Monthly returns less both fees.

    The performance fee is set aside month by month and paid at the end of
    the calendar year, on gains above the highest year-end value so far.
    """
    managed = returns - fees.management_per_year / _MONTHS_PER_YEAR
    year_start_value = highest_year_end = 1.0
    values = []
    for _, year in managed.groupby(pd.DatetimeIndex(managed.index).year):
        before_performance_fee = year_start_value * (1.0 + year).cumprod()
        gain = (before_performance_fee - highest_year_end).clip(lower=0.0)
        values.append(before_performance_fee - fees.performance_share * gain)
        year_start_value = float(values[-1].iloc[-1])
        highest_year_end = max(highest_year_end, year_start_value)
    kept = pd.concat(values)
    return kept / kept.shift(1, fill_value=1.0) - 1.0


__all__ = ["FundFees", "after_fund_fees", "fetch_trend_excess_monthly"]
