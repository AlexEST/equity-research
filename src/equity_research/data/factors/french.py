"""Kenneth French data library fetcher.

The library publishes factor returns as zipped CSVs at
``mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp``. Each zip
contains a single CSV with a quirky multi-section layout: monthly
returns first, then annual returns, separated by blank lines and a
new header. Values are quoted as **percent** (so ``0.18`` means
0.18%, not 18%).

This module pulls a few monthly series — UMD (momentum), RF (the
1-month T-bill return) and the market from the 3-factor file, and the
value-weighted top momentum and lowest-volatility deciles — parses the
monthly section, converts to decimals, and caches each as its own
parquet on disk so subsequent runs do not re-download. The library is
built on CRSP, which keeps delisted companies and their final returns,
so these portfolios have no survivorship bias. Months the library marks
as missing (``-99.99`` / ``-999``) are dropped, not parsed as returns.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx
import pandas as pd

from equity_research.logging import get_logger

_log = get_logger(__name__)

_DEFAULT_BASE_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp"
_PERCENT_TO_DECIMAL = 100.0
_MAX_MONTH = 12
_MISSING_VALUE_SENTINELS = frozenset({-99.99, -999.0})


@dataclass(frozen=True, slots=True)
class _MonthlySeries:
    """Where one monthly series lives in the library and in the cache."""

    archive: str
    column: str
    name: str

    @property
    def cache_file(self) -> str:
        return f"{self.name}_monthly.parquet"


_UMD = _MonthlySeries(archive="F-F_Momentum_Factor_CSV.zip", column="Mom", name="umd")
_RF = _MonthlySeries(archive="F-F_Research_Data_Factors_CSV.zip", column="RF", name="rf")
_MARKET_EXCESS = _MonthlySeries(
    archive="F-F_Research_Data_Factors_CSV.zip", column="Mkt-RF", name="mkt_rf"
)
# Both portfolio files list the value-weighted section first.
_MOMENTUM_TOP_DECILE = _MonthlySeries(
    archive="10_Portfolios_Prior_12_2_CSV.zip", column="Hi PRIOR", name="momentum_top_decile"
)
_LOW_VOL_DECILE = _MonthlySeries(
    archive="Portfolios_Formed_on_VAR_CSV.zip", column="Lo 10", name="low_vol_decile"
)


class FrenchDataFetcher:
    """Pull monthly factor series from the Kenneth French data library."""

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
        return self._fetch_monthly(_UMD, force_refresh=force_refresh)

    def fetch_rf_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the monthly risk-free return (decimal per month, the
        1-month T-bill), indexed by month-end date."""
        return self._fetch_monthly(_RF, force_refresh=force_refresh)

    def fetch_market_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted return of all US stocks (decimal per
        month, risk-free rate included), indexed by month-end date."""
        excess = self._fetch_monthly(_MARKET_EXCESS, force_refresh=force_refresh)
        return (excess + self.fetch_rf_monthly(force_refresh=force_refresh)).rename("market")

    def fetch_momentum_top_decile_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted tenth of stocks with the best 12-2
        month return, re-formed monthly (decimal, gross of costs)."""
        return self._fetch_monthly(_MOMENTUM_TOP_DECILE, force_refresh=force_refresh)

    def fetch_low_vol_decile_monthly(self, *, force_refresh: bool = False) -> pd.Series:
        """Return the value-weighted tenth of stocks with the lowest
        60-day variance, re-formed monthly (decimal, gross of costs)."""
        return self._fetch_monthly(_LOW_VOL_DECILE, force_refresh=force_refresh)

    def _fetch_monthly(self, spec: _MonthlySeries, *, force_refresh: bool) -> pd.Series:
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
        series = self._parse_monthly_column(csv_text, spec)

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
    def _parse_monthly_column(csv_text: str, spec: _MonthlySeries) -> pd.Series:
        """Walk lines until the monthly header that names ``spec.column``,
        then parse that column from YYYYMM rows until the section ends
        (blank line or annual header)."""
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
                # The monthly header is a row whose first cell is empty
                # (the date column has no name) and that names our column.
                labels = [p.lower() for p in parts]
                if parts[0] == "" and wanted in labels:
                    column_idx = labels.index(wanted)
                continue

            if len(parts) <= column_idx:
                break
            try:
                yyyymm = int(parts[0])
            except ValueError:
                break
            month = yyyymm % 100
            year = yyyymm // 100
            if not (1 <= month <= _MAX_MONTH):
                # Annual section starts with a 4-digit year here.
                break
            try:
                value = float(parts[column_idx])
            except ValueError:
                break
            if value in _MISSING_VALUE_SENTINELS:
                continue
            month_end = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
            rows.append((month_end, value / _PERCENT_TO_DECIMAL))

        if not rows:
            raise ValueError(f"no monthly {spec.column} rows parsed from French archive")

        idx = pd.DatetimeIndex([r[0] for r in rows], name="date")
        return pd.Series([r[1] for r in rows], index=idx, name=spec.name, dtype="float64")


__all__ = ["FrenchDataFetcher"]
