"""Monthly return of gold held through a fund, since February 1960.

Two public sources. SPDR Gold Shares (GLD), the largest gold fund,
publishes its closing price since November 2004. From the first full month
of GLD on that price is used; it already pays the fund's fee. Before that,
the return comes from the World Bank's commodity price table, less the
same fee. The table has the average price of each month, not the last
one, so those returns are smoother than what a holder went through and lag
the month-ends of other series by about half a month.

The terms of the GLD file forbid passing it on, so the cache stays in the
git-ignored ``data/`` and tests use made-up prices.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd

from equity_research.data.factors.workbook import read_sheet

# Linked from www.worldbank.org/en/research/commodity-markets; CC BY 4.0.
_TABLE_URL = (
    "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
    "related/CMO-Historical-Data-Monthly.xlsx"
)
_TABLE_SHEET, _TABLE_MONTH, _TABLE_HEADER = "Monthly Prices", "A", "Gold"
_GLD_URL = (
    "https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en"
)
_GLD_SHEET, _GLD_DATE, _GLD_CLOSE = "US GLD Historical Archive", "A", "B"
_FUND_FEE_PER_YEAR = 0.004
_MONTHS_PER_YEAR = 12
_TIMEOUT_SECONDS = 60.0
_NAME = "gold_fund"
_CACHE_FILE = "gold_fund_monthly.parquet"


def fetch_gold_fund_monthly(cache_dir: Path) -> pd.Series:
    """Return of each finished month (decimal), dated at month-end."""
    cache_path = cache_dir / _CACHE_FILE
    if not cache_path.exists():
        averages = _table_prices(_download(_TABLE_URL))
        joined = _join(averages, _gld_prices(_download(_GLD_URL)))
        cache_dir.mkdir(parents=True, exist_ok=True)
        joined.to_frame().to_parquet(cache_path)
    return pd.read_parquet(cache_path)[_NAME]


def _join(averages: pd.Series, gld: pd.Series) -> pd.Series:
    fund = gld.resample("ME").last().pct_change().iloc[1:]
    before = averages.pct_change().iloc[1:] - _FUND_FEE_PER_YEAR / _MONTHS_PER_YEAR
    joined = pd.concat([before[before.index < fund.index[0]], fund])
    # The archive is updated daily, so its last month may still be running.
    return joined.iloc[:-1].rename(_NAME)


def _table_prices(content: bytes) -> pd.Series:
    """Gold in dollars per ounce from the World Bank's table, by month."""
    rows = read_sheet(content, _TABLE_SHEET)
    header, column = next(
        (number, column)
        for number, row in enumerate(rows)
        for column, text in row.items()
        if text.strip() == _TABLE_HEADER
    )
    # The row below the header has the units and no month.
    months = [row for row in rows[header + 1 :] if _TABLE_MONTH in row and column in row]
    ends = pd.to_datetime([row[_TABLE_MONTH] for row in months], format="%YM%m")
    return pd.Series([float(row[column]) for row in months], index=ends + pd.offsets.MonthEnd(0))


def _gld_prices(content: bytes) -> pd.Series:
    rows = [row for row in read_sheet(content, _GLD_SHEET)[1:] if _GLD_CLOSE in row]
    closes = pd.Series(
        [row[_GLD_CLOSE] for row in rows],
        index=pd.to_datetime([row[_GLD_DATE] for row in rows], format="%d-%b-%Y"),
    )
    # Days without trading say so in words, such as "US Holiday".
    return pd.to_numeric(closes, errors="coerce").dropna()


def _download(url: str) -> bytes:
    response = httpx.get(url, timeout=_TIMEOUT_SECONDS, follow_redirects=True)
    response.raise_for_status()
    return response.content


__all__ = ["fetch_gold_fund_monthly"]
