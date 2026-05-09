"""Kenneth French data library fetcher.

The library publishes factor returns as zipped CSVs at
``mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp``. Each zip
contains a single CSV with a quirky multi-section layout: monthly
returns first, then annual returns, separated by blank lines and a
new header. Values are quoted as **percent** (so ``0.18`` means
0.18%, not 18%).

This module pulls only the monthly UMD (momentum) series, parses
the monthly section, converts to decimals, and caches the result as
a parquet on disk so subsequent runs do not re-download.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import httpx
import pandas as pd

from equity_research.logging import get_logger

_log = get_logger(__name__)

_DEFAULT_BASE_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp"
_UMD_ARCHIVE = "F-F_Momentum_Factor_CSV.zip"
_PERCENT_TO_DECIMAL = 100.0
_MAX_MONTH = 12
_MIN_FIELDS_PER_ROW = 2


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
        cache_path = self._cache_dir / "umd_monthly.parquet"
        if cache_path.exists() and not force_refresh:
            _log.debug("french.cache_hit", series="UMD", cache=str(cache_path))
            return pd.read_parquet(cache_path)["umd"]

        url = f"{self._base_url}/{_UMD_ARCHIVE}"
        _log.info("french.fetch", url=url)
        with httpx.Client(timeout=httpx.Timeout(60.0), transport=self._transport) as client:
            response = client.get(url)
            response.raise_for_status()
            zip_bytes = response.content

        csv_text = self._extract_single_csv(zip_bytes)
        series = self._parse_monthly_section(csv_text)

        self._cache_dir.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"umd": series}).to_parquet(cache_path)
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
    def _parse_monthly_section(csv_text: str) -> pd.Series:
        """Walk lines until we find the monthly data, parse YYYYMM
        rows until the section ends (blank line or annual header)."""
        rows: list[tuple[pd.Timestamp, float]] = []
        in_data = False
        for raw_line in csv_text.splitlines():
            line = raw_line.strip()
            if not line:
                if in_data:
                    break
                continue

            parts = [p.strip() for p in line.split(",")]
            if not in_data:
                # The monthly header is a row whose first cell is empty
                # (date column has no name) and whose second cell is
                # the column label "Mom".
                if (
                    len(parts) >= _MIN_FIELDS_PER_ROW
                    and parts[0] == ""
                    and "mom" in parts[1].lower()
                ):
                    in_data = True
                continue

            if len(parts) < _MIN_FIELDS_PER_ROW:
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
                value = float(parts[1])
            except ValueError:
                break
            month_end = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
            rows.append((month_end, value / _PERCENT_TO_DECIMAL))

        if not rows:
            raise ValueError("no monthly UMD rows parsed from French archive")

        idx = pd.DatetimeIndex([r[0] for r in rows], name="date")
        return pd.Series([r[1] for r in rows], index=idx, name="umd", dtype="float64")


__all__ = ["FrenchDataFetcher"]
