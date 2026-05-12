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

        Walks year directories explicitly rather than relying on a glob
        pattern: ``pl.scan_parquet`` glob handling on Windows treats
        forward and back slashes inconsistently, and the file count
        per security stays small enough that the per-file read cost is
        negligible.
        """
        prices_dir = self._root / "prices_daily"
        if not prices_dir.exists():
            return _empty_frame()
        frames: list[pl.DataFrame] = []
        for year_dir in sorted(prices_dir.iterdir()):
            if not year_dir.is_dir() or not year_dir.name.startswith("year="):
                continue
            file_path = year_dir / "prices.parquet"
            if not file_path.exists():
                continue
            year_frame = pl.read_parquet(file_path)
            year_frame = year_frame.filter(pl.col("security_id") == security_id)
            if year_frame.height > 0:
                frames.append(year_frame)
        if not frames:
            return _empty_frame()
        return pl.concat(frames, how="vertical").sort("date")

    # ----- write -----

    def upsert_security_year(
        self,
        year: int,
        security_id: int,
        frame: pl.DataFrame,
    ) -> None:
        """Upsert this security's rows in the given year by ``date``.

        ``frame`` must follow :data:`PRICES_SCHEMA` and contain only
        rows whose ``date`` falls inside ``year``. Existing rows for
        this security on dates that appear in ``frame`` are dropped;
        rows on dates not in ``frame`` are preserved. This preserves
        the daily-bulk pattern (one row per call) without erasing
        backfilled history.
        """
        if frame.is_empty():
            return
        if frame.schema != PRICES_SCHEMA:
            frame = frame.cast(PRICES_SCHEMA, strict=True)
        existing = self.read_year(year)
        if existing.height > 0:
            new_dates = frame["date"].to_list()
            existing = existing.filter(
                ~((pl.col("security_id") == security_id) & pl.col("date").is_in(new_dates))
            )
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


class PrefetchedPricesStorage:
    """Adapter mirroring :meth:`PricesStorage.read_security` but
    answering from an in-memory cache built once at construction.

    Use this in workloads that call ``read_security`` repeatedly per
    ``security_id`` (the engine reads it from ``_prices_at`` and
    ``_prices_window`` once per rebalance per traded security). At
    full-universe scale (~7k securities x 180 rebalances) the
    per-call parquet open dominates wall time; preloading all years
    once trades ~500 MB of memory for two orders of magnitude
    fewer file opens.

    The interface is intentionally narrow: only ``read_security`` is
    implemented because that is what the engine and signal layer
    use. ``upsert_*`` methods are not provided — this adapter is
    read-only and meant for backtest runs.
    """

    def __init__(self, source: PricesStorage) -> None:
        self._cache: dict[int, pl.DataFrame] = {}
        prices_dir = source._root / "prices_daily"
        if not prices_dir.exists():
            return
        # Streaming concat: read each year file once, append to the
        # per-security list, concat at the end.
        per_sid_parts: dict[int, list[pl.DataFrame]] = {}
        for year_dir in sorted(prices_dir.iterdir()):
            if not year_dir.is_dir() or not year_dir.name.startswith("year="):
                continue
            file_path = year_dir / "prices.parquet"
            if not file_path.exists():
                continue
            year_pl = pl.read_parquet(file_path)
            for (sid_value,), group in year_pl.group_by(["security_id"]):
                per_sid_parts.setdefault(int(sid_value), []).append(group)
        for sid, parts in per_sid_parts.items():
            self._cache[sid] = pl.concat(parts, how="vertical").sort("date")

    def read_security(self, security_id: int) -> pl.DataFrame:
        df = self._cache.get(int(security_id))
        if df is None:
            return _empty_frame()
        return df

    @property
    def n_cached(self) -> int:
        return len(self._cache)


__all__ = ["PRICES_SCHEMA", "PrefetchedPricesStorage", "PricesStorage"]
