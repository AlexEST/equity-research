"""Cash in euros and the price of a euro, from the European Central Bank.

The bank publishes the euro short-term rate since October 2019 and kept
Eonia, which it replaced, until 2021. Eonia ran about 0.085 points a year
higher, which is left in. Its reference rate of the dollar goes back to
January 1999, when the euro began.
"""

from __future__ import annotations

import io
from pathlib import Path

import httpx
import pandas as pd

_URL = "https://data-api.ecb.europa.eu/service/data"
_EONIA, _EURO_SHORT_TERM_RATE = "EON/D.EONIA_TO.RATE", "EST/B.EU000A2X2A25.WT"
_DOLLAR_REFERENCE_RATE = "EXR/D.USD.EUR.SP00.A"
_DAY, _VALUE = "TIME_PERIOD", "OBS_VALUE"
_PERCENT_TO_DECIMAL = 100.0
_DAYS_PER_YEAR = 360
_TIMEOUT_SECONDS = 60.0
_CASH_NAME, _DOLLAR_NAME = "euro_cash", "dollars_per_euro"
_CASH_CACHE_FILE = "euro_cash_monthly.parquet"
_DOLLAR_CACHE_FILE = "dollars_per_euro_monthly.parquet"


def fetch_euro_cash_monthly(cache_dir: Path) -> pd.Series:
    """Interest of each finished month (decimal), dated at month-end."""
    cache_path = cache_dir / _CASH_CACHE_FILE
    if not cache_path.exists():
        percent_a_year = _splice(_download(_EONIA), _download(_EURO_SHORT_TERM_RATE))
        cache_dir.mkdir(parents=True, exist_ok=True)
        interest = _compound_by_month(percent_a_year / _PERCENT_TO_DECIMAL)
        interest.to_frame().to_parquet(cache_path)
    return pd.read_parquet(cache_path)[_CASH_NAME]


def fetch_dollars_per_euro_monthly(cache_dir: Path) -> pd.Series:
    """The last rate of each finished month, dated at month-end."""
    cache_path = cache_dir / _DOLLAR_CACHE_FILE
    if not cache_path.exists():
        last_of_month = _download(_DOLLAR_REFERENCE_RATE).resample("ME").last()
        cache_dir.mkdir(parents=True, exist_ok=True)
        # The rates end within a month.
        last_of_month.iloc[:-1].rename(_DOLLAR_NAME).to_frame().to_parquet(cache_path)
    return pd.read_parquet(cache_path)[_DOLLAR_NAME]


def _splice(old: pd.Series, new: pd.Series) -> pd.Series:
    return pd.concat([old[old.index < new.index[0]], new])


def _compound_by_month(rates: pd.Series) -> pd.Series:
    # A quote also covers the weekend or holiday that follows it.
    every_day = rates.resample("D").ffill()
    monthly = (1.0 + every_day / _DAYS_PER_YEAR).resample("ME").prod() - 1.0
    # The quotes end within a month.
    return monthly.iloc[:-1].rename(_CASH_NAME)


def _download(series: str) -> pd.Series:
    response = httpx.get(f"{_URL}/{series}", params={"format": "csvdata"}, timeout=_TIMEOUT_SECONDS)
    response.raise_for_status()
    quotes = pd.read_csv(
        io.StringIO(response.text), usecols=[_DAY, _VALUE], index_col=_DAY, parse_dates=True
    )
    return quotes[_VALUE].dropna()


__all__ = ["fetch_dollars_per_euro_monthly", "fetch_euro_cash_monthly"]
