"""Year-partitioned Parquet storage for daily OHLCV bars.

Layout::

    {parquet_dir}/prices_daily/year={Y}/prices.parquet

One file per calendar year, holding bars for every security that
trades in that year. This shape favours the cross-sectional rebalance
pattern (read one file → all securities for that year → factor scoring)
over the per-ticker scan pattern (which would prefer per-security
files). With ~8 issuers in step 4b the per-ticker rewrite cost is
negligible; the layout scales further by partitioning on exchange or
adding hive sub-directories per security_id when the universe grows.

Writes are atomic: tmp + rename. Reads return an empty frame with the
canonical schema if the year file is missing, so downstream code can
treat absence and emptiness identically.

Concurrency model: single-writer. The ingest pipeline is sequential
and single-process; Postgres handles locking for the bitemporal CA
table, parquet handles its own atomicity at the file level.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

PRICES_SCHEMA = pl.Schema(
    {
        "security_id": pl.Int64,
        "ticker": pl.Utf8,
        "date": pl.Date,
        "open": pl.Float64,
        "high": pl.Float64,
        "low": pl.Float64,
        "close": pl.Float64,
        "volume": pl.Int64,
        "adjusted_close": pl.Float64,
    }
)


def _empty_frame() -> pl.DataFrame:
    return pl.DataFrame(schema=PRICES_SCHEMA)


class PricesStorage:
    """Reader/writer for year-partitioned parquet bars.

    All methods are pure with respect to disk: no in-memory cache
    between calls, so a follow-up reader sees the freshest write.
    """

    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    # ----- paths -----

    def year_path(self, year: int) -> Path:
        return self._root / "prices_daily" / f"year={year}" / "prices.parquet"

    # ----- read -----

    def read_year(self, year: int) -> pl.DataFrame:
        path = self.year_path(year)
        if not path.exists():
            return _empty_frame()
        return pl.read_parquet(path)

    def read_security(self, security_id: int) -> pl.DataFrame:
        """Read the full history for one security across all year files.

        Returns an empty frame if the security has no rows on disk.
        """
        prices_dir = self._root / "prices_daily"
        if not prices_dir.exists():
            return _empty_frame()
        # ``year=*/prices.parquet`` — let Polars discover the partitions.
        glob = str(prices_dir / "year=*" / "prices.parquet")
        try:
            scan = pl.scan_parquet(glob)
        except FileNotFoundError:
            return _empty_frame()
        return scan.filter(pl.col("security_id") == security_id).sort("date").collect()

    # ----- write -----

    def upsert_security_year(
        self,
        year: int,
        security_id: int,
        frame: pl.DataFrame,
    ) -> None:
        """Replace this security's rows in the given year with ``frame``.

        ``frame`` must follow :data:`PRICES_SCHEMA` and contain only
        rows whose ``date`` falls inside ``year``. The existing year
        file is read, this security's rows are dropped, then ``frame``
        is concatenated and the result rewritten atomically.
        """
        if frame.is_empty():
            return
        if frame.schema != PRICES_SCHEMA:
            frame = frame.cast(PRICES_SCHEMA, strict=True)
        existing = self.read_year(year)
        if existing.height > 0:
            existing = existing.filter(pl.col("security_id") != security_id)
        combined = pl.concat([existing, frame], how="vertical_relaxed")
        combined = combined.sort(["date", "security_id"])
        self._write_atomic(year, combined)

    def upsert_security(
        self,
        security_id: int,
        frame: pl.DataFrame,
    ) -> list[int]:
        """Split ``frame`` by year and upsert each year file independently.

        Returns the sorted list of years touched (empty if ``frame`` had
        no rows), so the caller can log / progress-report.
        """
        if frame.is_empty():
            return []
        if frame.schema != PRICES_SCHEMA:
            frame = frame.cast(PRICES_SCHEMA, strict=True)
        years_seen: set[int] = set()
        for year_value in frame["date"].dt.year().unique().sort().to_list():
            year = int(year_value)
            slice_for_year = frame.filter(pl.col("date").dt.year() == year)
            self.upsert_security_year(year, security_id, slice_for_year)
            years_seen.add(year)
        return sorted(years_seen)

    # ----- internals -----

    def _write_atomic(self, year: int, frame: pl.DataFrame) -> None:
        path = self.year_path(year)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        frame.write_parquet(tmp)
        tmp.replace(path)


__all__ = ["PRICES_SCHEMA", "PricesStorage"]
