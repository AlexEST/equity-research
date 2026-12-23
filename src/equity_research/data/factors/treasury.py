"""Ten-year US Treasury bonds: yields from FRED, returns worked out here.

FRED publishes the yield of a constant ten-year maturity (``DGS10``,
daily since 1962, no key needed for the CSV), not the return of holding
the bond. :func:`par_bond_returns` derives it: each day a ten-year bond
is bought at par, earns its coupon until the next quote and is sold at
the price the new yield implies.
"""

from __future__ import annotations

import io
from pathlib import Path

import httpx
import pandas as pd

_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
_SERIES_ID = "DGS10"
_CACHE_FILE = "treasury_10y_yield.parquet"
_TIMEOUT_SECONDS = 60.0
_PERCENT_TO_DECIMAL = 100.0
_COUPONS_PER_YEAR = 2
_COUPONS_TO_MATURITY = 10 * _COUPONS_PER_YEAR
_DAYS_PER_YEAR = 365


def fetch_ten_year_yields(cache_dir: Path) -> pd.Series:
    """Ten-year yield (decimal, annual) on each day it was quoted."""
    cache_path = cache_dir / _CACHE_FILE
    if not cache_path.exists():
        response = httpx.get(_URL, params={"id": _SERIES_ID}, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        quotes = pd.read_csv(
            io.StringIO(response.text), index_col="observation_date", parse_dates=True
        )
        cache_dir.mkdir(parents=True, exist_ok=True)
        (quotes[[_SERIES_ID]].dropna() / _PERCENT_TO_DECIMAL).to_parquet(cache_path)
    return pd.read_parquet(cache_path)[_SERIES_ID]


def par_bond_returns(yields: pd.Series) -> pd.Series:
    """Total return from each quote to the next of a ten-year bond bought at par."""
    coupon = yields.shift(1)
    days_held = yields.index.to_series().diff().dt.days
    period_yield = yields / _COUPONS_PER_YEAR
    discount = (1.0 + period_yield) ** -_COUPONS_TO_MATURITY
    price = coupon / _COUPONS_PER_YEAR * (1.0 - discount) / period_yield + discount
    accrued = coupon * days_held / _DAYS_PER_YEAR
    return (price - 1.0 + accrued).iloc[1:].rename("treasury_10y")


__all__ = ["fetch_ten_year_yields", "par_bond_returns"]
