"""Risk-free rate providers (step 5c-iii-B-1).

The backtester computes excess returns by subtracting a per-trading-
day risk-free rate from the portfolio's daily total returns. The
exact source is pluggable: tests use :class:`FlatRateProvider` to
keep the suite hermetic; the validation scripts use
:class:`MonthlyRateProvider` over the Ken French monthly RF;
:class:`FredRateProvider` pulls the 3-month T-bill (FRED series
``DGS3MO``) with an on-disk CSV cache when a key is configured.

FRED rationale: the user spec (2026-05-09) explicitly calls for
3-month T-bill as the proxy. Cache is local so the backtester does
not re-hit FRED on every run; the cache merges new dates with the
existing rows so an incremental fetch over a longer window only
costs the new tail.

Forward-fill semantics: FRED publishes the rate on business days
only. We forward-fill so a weekend / holiday calendar day inherits
the most recent business-day rate, which is the standard convention
for risk-free overlay in daily backtests.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

import pandas as pd

from equity_research.config import Settings, get_settings
from equity_research.logging import get_logger

_log = get_logger(__name__)

TRADING_DAYS_PER_YEAR = 252.0
_MONTHS_PER_YEAR = 12.0
DEFAULT_FRED_SERIES = "DGS3MO"
_PERCENT_TO_DECIMAL = 100.0


class RiskFreeRateProvider(Protocol):
    """Daily annual risk-free rate as a decimal, indexed by ``Timestamp``.

    The convention is: ``annual_rate = 0.0525`` represents 5.25% APR.
    Convert to per-trading-day with :func:`to_daily_rate`.
    """

    def get_rates(self, start: date, end: date) -> pd.Series: ...


@dataclass(frozen=True, slots=True)
class FlatRateProvider:
    """Constant annual rate over the entire window. Useful for tests
    and as the default provider when FRED is unavailable.
    """

    annual_rate: float = 0.0

    def get_rates(self, start: date, end: date) -> pd.Series:
        idx = pd.date_range(start, end, freq="D")
        return pd.Series(self.annual_rate, index=idx, dtype="float64", name="rf_annual")


class FredRateProvider:
    """3-month T-bill rate (or any FRED series) with an on-disk cache.

    Cache layout: ``{cache_dir}/{series_id}.csv`` with one row per
    calendar day (forward-filled across weekends/holidays). The
    provider merges fresh fetches into the cache so successive runs
    only refetch the new tail.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        cache_dir: Path | None = None,
        series_id: str = DEFAULT_FRED_SERIES,
        settings: Settings | None = None,
    ) -> None:
        s = settings or get_settings()
        self._api_key = api_key if api_key is not None else s.fred_api_key
        self._cache_dir = Path(cache_dir) if cache_dir is not None else Path(s.fred_cache_dir)
        self._series_id = series_id
        if not self._api_key:
            raise ValueError(
                "FRED_API_KEY is empty; set it in .env or pass api_key= to FredRateProvider"
            )

    def get_rates(self, start: date, end: date) -> pd.Series:
        cached = self._read_cache()
        ts_start = pd.Timestamp(start)
        ts_end = pd.Timestamp(end)
        if (
            cached is not None
            and not cached.empty
            and cached.index.min() <= ts_start
            and cached.index.max() >= ts_end
        ):
            _log.debug("rates.fred.cache_hit", series=self._series_id, rows=len(cached))
            return cached.loc[ts_start:ts_end]

        fresh = self._fetch(ts_start, ts_end)
        merged = self._merge(cached, fresh)
        self._write_cache(merged)
        return merged.loc[ts_start:ts_end]

    # ----- internals -----

    def _cache_path(self) -> Path:
        return self._cache_dir / f"{self._series_id}.csv"

    def _read_cache(self) -> pd.Series | None:
        path = self._cache_path()
        if not path.exists():
            return None
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        return df["rf_annual"].astype("float64")

    def _write_cache(self, series: pd.Series) -> None:
        path = self._cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        series.rename("rf_annual").to_csv(path, index_label="date")

    def _fetch(self, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
        # Imported lazily so the module loads even if fredapi is not
        # installed (e.g. CI smoke without optional deps).
        from fredapi import Fred  # noqa: PLC0415

        fred = Fred(api_key=self._api_key)
        raw = fred.get_series(self._series_id, observation_start=start, observation_end=end)
        # FRED publishes T-bill rates as percentages; convert to decimal.
        decimal = (raw / _PERCENT_TO_DECIMAL).rename("rf_annual").astype("float64")
        # Forward-fill across weekends/holidays so the daily index has no gaps.
        return decimal.asfreq("D").ffill()

    @staticmethod
    def _merge(cached: pd.Series | None, fresh: pd.Series) -> pd.Series:
        if cached is None or cached.empty:
            return fresh
        combined = pd.concat([cached, fresh])
        return combined[~combined.index.duplicated(keep="last")].sort_index()


class MonthlyRateProvider:
    """Risk-free rate from a series of monthly returns.

    Built for the Ken French ``RF`` series (1-month T-bill return per
    month, decimal, indexed by month-end) — the RF the validation
    scripts use since 2026-12-18, chosen over FRED because it needs no
    API key and matches the factor files it is compared against.

    ``get_rates`` gives every calendar day its month's return x 12, so
    the engine's per-trading-day split (annual / 252) adds back up to
    about that month's return. ``monthly_on`` serves the same numbers
    to monthly regressions. Both refuse a month the series lacks
    rather than filling it.
    """

    def __init__(self, monthly_returns: pd.Series) -> None:
        by_month = monthly_returns.astype("float64").copy()
        by_month.index = pd.DatetimeIndex(by_month.index).to_period("M")
        self._by_month = by_month

    def get_rates(self, start: date, end: date) -> pd.Series:
        days = pd.date_range(start, end, freq="D")
        monthly = self._lookup(days.to_period("M"))
        return pd.Series(
            monthly.to_numpy() * _MONTHS_PER_YEAR, index=days, dtype="float64", name="rf_annual"
        )

    def monthly_on(self, month_ends: pd.DatetimeIndex) -> pd.Series:
        monthly = self._lookup(month_ends.to_period("M"))
        return pd.Series(monthly.to_numpy(), index=month_ends, dtype="float64", name="rf_monthly")

    def _lookup(self, months: pd.PeriodIndex) -> pd.Series:
        found = self._by_month.reindex(months)
        missing = sorted({str(m) for m, v in zip(months, found, strict=True) if pd.isna(v)})
        if missing:
            raise ValueError(f"no monthly risk-free rate for {', '.join(missing)}")
        return found


def to_daily_rate(annual_rate: float) -> float:
    """Annual rate (decimal) -> per-trading-day rate."""
    return annual_rate / TRADING_DAYS_PER_YEAR


def daily_rates(rf_annual: pd.Series, index: pd.Index) -> pd.Series:
    """Per-trading-day risk-free rate on ``index``.

    ``rf_annual`` is the annual-rate Series produced by a provider;
    we forward-fill onto ``index`` so a calendar-day index matches a
    trading-day index without gaps, then convert each annual rate to
    a per-trading-day rate.
    """
    return (rf_annual.reindex(index, method="ffill") / TRADING_DAYS_PER_YEAR).rename("rf_daily")


def daily_excess_returns(
    returns: pd.Series,
    rf_annual: pd.Series,
) -> pd.Series:
    """Subtract the daily-aligned risk-free overlay from ``returns``."""
    return (returns - daily_rates(rf_annual, returns.index)).rename("excess_return")


__all__ = [
    "DEFAULT_FRED_SERIES",
    "TRADING_DAYS_PER_YEAR",
    "FlatRateProvider",
    "FredRateProvider",
    "MonthlyRateProvider",
    "RiskFreeRateProvider",
    "daily_excess_returns",
    "daily_rates",
    "to_daily_rate",
]
