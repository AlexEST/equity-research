"""What cash in euros earns: the overnight rate of the euro area.

The European Central Bank publishes the euro short-term rate since October
2019 and kept Eonia, which it replaced, until 2021. Eonia ran about 0.085
points a year higher, which is left in.
"""

from __future__ import annotations

import io
from pathlib import Path

import httpx
import pandas as pd

_URL = "https://data-api.ecb.europa.eu/service/data"
_EONIA, _EURO_SHORT_TERM_RATE = "EON/D.EONIA_TO.RATE", "EST/B.EU000A2X2A25.WT"
_DAY, _PERCENT_PER_YEAR = "TIME_PERIOD", "OBS_VALUE"
_PERCENT_TO_DECIMAL = 100.0
_DAYS_PER_YEAR = 360
_TIMEOUT_SECONDS = 60.0
_NAME = "euro_cash"
_CACHE_FILE = "euro_cash_monthly.parquet"


def fetch_euro_cash_monthly(cache_dir: Path) -> pd.Series:
    """Interest of each finished month (decimal), dated at month-end."""
    cache_path = cache_dir / _CACHE_FILE
    if not cache_path.exists():
        rates = _splice(_download(_EONIA), _download(_EURO_SHORT_TERM_RATE))
        cache_dir.mkdir(parents=True, exist_ok=True)
        _compound_by_month(rates).to_frame().to_parquet(cache_path)
    return pd.read_parquet(cache_path)[_NAME]


def _splice(old: pd.Series, new: pd.Series) -> pd.Series:
    return pd.concat([old[old.index < new.index[0]], new])


def _compound_by_month(rates: pd.Series) -> pd.Series:
    # A quote also covers the weekend or holiday that follows it.
    every_day = rates.resample("D").ffill()
    monthly = (1.0 + every_day / _DAYS_PER_YEAR).resample("ME").prod() - 1.0
    # The quotes end within a month.
    return monthly.iloc[:-1].rename(_NAME)


def _download(series: str) -> pd.Series:
    response = httpx.get(f"{_URL}/{series}", params={"format": "csvdata"}, timeout=_TIMEOUT_SECONDS)
    response.raise_for_status()
    quotes = pd.read_csv(
        io.StringIO(response.text),
        usecols=[_DAY, _PERCENT_PER_YEAR],
        index_col=_DAY,
        parse_dates=True,
    )[_PERCENT_PER_YEAR]
    return quotes.dropna() / _PERCENT_TO_DECIMAL


__all__ = ["fetch_euro_cash_monthly"]
