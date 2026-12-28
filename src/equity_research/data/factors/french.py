"""Kenneth French data library fetcher.

The library publishes factor returns as zipped CSVs at
``mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp``. Each zip
contains a single CSV with a quirky multi-section layout: monthly
returns first, then annual returns, separated by blank lines and a
new header. Values are quoted as **percent** (so ``0.18`` means
0.18%, not 18%).

This module pulls a few monthly series — UMD (momentum), RF (the
1-month T-bill return) and the market from the 3-factor file, and the
value-weighted top deciles by momentum, low volatility, profitability and
value — and the daily market from the daily 3-factor file. It parses the first section
with the wanted column, converts to decimals, and caches each as its own
parquet on disk so subsequent runs do not re-download. The library is
built on CRSP, which keeps delisted companies and their final returns,
so these portfolios have no survivorship bias. The regional files are
built on Bloomberg data and do not say how they treat delisted companies.
Periods the library marks as missing (``-99.99`` / ``-999``) are dropped,
not parsed as returns.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

import httpx
import pandas as pd

from equity_research.logging import get_logger

_log = get_logger(__name__)

_DEFAULT_BASE_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp"
_PERCENT_TO_DECIMAL = 100.0
_MISSING_VALUE_SENTINELS = frozenset({-99.99, -999.0})


class Region(StrEnum):
    """Regions outside the US, spelled as in the library's file names."""

    EUROPE = "Europe"
    JAPAN = "Japan"


@dataclass(frozen=True, slots=True)
class _Series:
    """Where one series lives in the library and in the cache."""

    archive: str
    column: str
    name: str
    frequency: str = "monthly"

    @property
    def cache_file(self) -> str:
        return f"{self.name}_{self.frequency}.parquet"


_UMD = _Series(archive="F-F_Momentum_Factor_CSV.zip", column="Mom", name="umd")
_RF = _Series(archive="F-F_Research_Data_Factors_CSV.zip", column="RF", name="rf")
_MARKET_EXCESS = _Series(
    archive="F-F_Research_Data_Factors_CSV.zip", column="Mkt-RF", name="mkt_rf"
)
_MARKET_EXCESS_DAILY = _Series(
    archive="F-F_Research_Data_Factors_daily_CSV.zip",
    column="Mkt-RF",
    name="mkt_rf",
    frequency="daily",
)
# All portfolio files list the value-weighted section first.
_MOMENTUM_TOP_DECILE = _Series(
    archive="10_Portfolios_Prior_12_2_CSV.zip", column="Hi PRIOR", name="momentum_top_decile"
)
_LOW_VOL_DECILE = _Series(
    archive="Portfolios_Formed_on_VAR_CSV.zip", column="Lo 10", name="low_vol_decile"
)
_PROFITABILITY_TOP_DECILE = _Series(
    archive="Portfolios_Formed_on_OP_CSV.zip", column="Hi 10", name="profitability_top_decile"
)
_VALUE_TOP_DECILE = _Series(
    archive="Portfolios_Formed_on_BE-ME_CSV.zip", column="Hi 10", name="value_top_decile"
)


class FrenchDataFetcher:
    """Pull factor series from the Kenneth French data library."""

    def __init__(
        self,
        *,
        cache_dir: Path,
        base_url: str = _DEFAULT_BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._cache_dir = Path(cache_dir)
        self._base_url = base_url
        self._transport = transport

    def fetch_umd_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return monthly UMD returns (decimal), indexed by month-end date."""
        return self._fetch(_UMD, force_refresh=force_refresh)

    def fetch_rf_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the monthly risk-free return (decimal per month, the
        1-month T-bill), indexed by month-end date."""
        return self._fetch(_RF, force_refresh=force_refresh)

    def fetch_market_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted return of all US stocks (decimal per
        month, risk-free rate included), indexed by month-end date."""
        excess = self._fetch(_MARKET_EXCESS, force_refresh=force_refresh)
        return (excess + self.fetch_rf_monthly(force_refresh=force_refresh)).rename("market")

    def fetch_market_excess_daily(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the daily value-weighted return of all US stocks over the
        risk-free rate (decimal), from July 1926. The file's own daily RF is
        rounded to 0.01%, too coarse to add back: use the monthly one."""
        return self._fetch(_MARKET_EXCESS_DAILY, force_refresh=force_refresh)

    def fetch_momentum_top_decile_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted tenth of stocks with the best 12-2
        month return, re-formed monthly (decimal, gross of costs)."""
        return self._fetch(_MOMENTUM_TOP_DECILE, force_refresh=force_refresh)

    def fetch_low_vol_decile_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted tenth of stocks with the lowest
        60-day variance, re-formed monthly (decimal, gross of costs)."""
        return self._fetch(_LOW_VOL_DECILE, force_refresh=force_refresh)

    def fetch_profitability_top_decile_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted tenth of stocks with the highest
        operating profit to book equity, re-formed each June on the prior
        fiscal year (decimal per month, gross of costs)."""
        return self._fetch(_PROFITABILITY_TOP_DECILE, force_refresh=force_refresh)

    def fetch_value_top_decile_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted tenth of stocks with the highest book
        to market equity, re-formed each June on the prior fiscal year
        (decimal per month, gross of costs)."""
        return self._fetch(_VALUE_TOP_DECILE, force_refresh=force_refresh)

    def fetch_regional_market_monthly(self, region: Region) -> pd.Series:
        """Return the value-weighted return of a region's stocks in US
        dollars (decimal per month, US T-bill included), from July 1990."""
        excess = self._fetch(
            _Series(
                archive=f"{region}_3_Factors_CSV.zip",
                column="Mkt-RF",
                name=f"{region.lower()}_mkt_rf",
            ),
            force_refresh=False,
        )
        return (excess + self.fetch_rf_monthly()).dropna().rename(f"{region.lower()}_market")

    def fetch_regional_momentum_monthly(self, region: Region) -> pd.Series:
        """Return the value-weighted fifth of a region's biggest stocks
        with the best 12-2 month return, re-formed monthly (US dollars,
        decimal per month, gross of costs), from November 1990."""
        return self._fetch(
            _Series(
                archive=f"{region}_25_Portfolios_ME_Prior_12_2_CSV.zip",
                column="BIG HiPRIOR",
                name=f"{region.lower()}_big_momentum",
            ),
            force_refresh=False,
        )

    def fetch_regional_profitability_monthly(self, region: Region) -> pd.Series:
        """Return the value-weighted fifth of a region's biggest stocks
        with the highest operating profit to book equity, re-formed each
        June (US dollars, decimal per month, gross of costs), from July 1990."""
        return self._fetch(
            _Series(
                archive=f"{region}_25_Portfolios_ME_OP_CSV.zip",
                column="BIG HiOP",
                name=f"{region.lower()}_big_profitability",
            ),
            force_refresh=False,
        )

    def _fetch(self, spec: _Series, *, force_refresh: bool) -> pd.Series:
        cache_path = self._cache_dir / spec.cache_file
        if cache_path.exists() and not force_refresh:
            _log.debug("french.cache_hit", series=spec.name, cache=str(cache_path))
            return pd.read_parquet(cache_path)[spec.name]

        url = f"{self._base_url}/{spec.archive}"
        _log.info("french.fetch", url=url)
        with httpx.Client(timeout=httpx.Timeout(60.0), transport=self._transport) as client:
            response = client.get(url)
            response.raise_for_status()
            zip_bytes = response.content

        csv_text = self._extract_single_csv(zip_bytes)
        series = self._parse_column(csv_text, spec)

        self._cache_dir.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({spec.name: series}).to_parquet(cache_path)
        return series

    # ----- internals -----

    @staticmethod
    def _extract_single_csv(zip_bytes: bytes) -> str:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not csv_names:
                raise ValueError("French archive has no CSV inside")
            with zf.open(csv_names[0]) as fh:
                return fh.read().decode("utf-8", errors="replace")

    @staticmethod
    def _parse_column(csv_text: str, spec: _Series) -> pd.Series:
        """Walk lines until the header that names ``spec.column``, then
        parse that column from dated rows until the section ends (blank
        line or annual header)."""
        rows: list[tuple[pd.Timestamp, float]] = []
        column_idx: int | None = None
        wanted = spec.column.lower()
        for raw_line in csv_text.splitlines():
            line = raw_line.strip()
            if not line:
                if column_idx is not None:
                    break
                continue

            parts = [p.strip() for p in line.split(",")]
            if column_idx is None:
                # The header is a row whose first cell is empty
                # (the date column has no name) and that names our column.
                labels = [p.lower() for p in parts]
                if parts[0] == "" and wanted in labels:
                    column_idx = labels.index(wanted)
                continue

            if len(parts) <= column_idx:
                break
            day = _parse_day(parts[0])
            if day is None:
                break
            try:
                value = float(parts[column_idx])
            except ValueError:
                break
            if value in _MISSING_VALUE_SENTINELS:
                continue
            rows.append((day, value / _PERCENT_TO_DECIMAL))

        if not rows:
            raise ValueError(f"no {spec.frequency} {spec.column} rows parsed from French archive")

        idx = pd.DatetimeIndex([r[0] for r in rows], name="date")
        return pd.Series([r[1] for r in rows], index=idx, name=spec.name, dtype="float64")


def _parse_day(cell: str) -> pd.Timestamp | None:
    """``YYYYMM`` as its month-end, ``YYYYMMDD`` as itself. None for any
    other cell, such as the bare year of the annual section."""
    try:
        return pd.Timestamp(datetime.strptime(cell, "%Y%m")) + pd.offsets.MonthEnd(0)
    except ValueError:
        pass
    try:
        return pd.Timestamp(datetime.strptime(cell, "%Y%m%d"))
    except ValueError:
        return None


__all__ = ["FrenchDataFetcher", "Region"]
