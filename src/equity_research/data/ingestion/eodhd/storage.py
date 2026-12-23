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

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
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


@dataclass(frozen=True, slots=True)
class PriceScope:
    """The part of the store that is needed. No ``security_ids`` means all of them."""

    first_year: int
    security_ids: frozenset[int] | None = None


class PriceHistory:
    """The stored bars, read-only, narrowed to a scope if one is given.

    It cannot write on purpose: a year file rewritten from a narrowed
    read would lose every security outside the scope.
    """

    def __init__(self, root: Path, scope: PriceScope | None = None) -> None:
        self._root = Path(root)
        self._scope = scope

    def scan_years(self) -> Iterator[pl.LazyFrame]:
        """The bars in scope, one lazy frame per year file."""
        for path in self._year_files(self._scope.first_year if self._scope else None):
            yield self._securities_in_scope(pl.scan_parquet(path, hive_partitioning=False))

    def panel(self, value: pl.Expr) -> pd.DataFrame:
        """``value`` as a date x security table with a row for every trading day.

        A day on which only securities outside the scope traded keeps
        its row, left empty: the look-back windows count rows.
        """
        columns = (pl.col("security_id"), pl.col("date"), value.alias("value"))
        years = [year.select(columns).collect() for year in self.scan_years()]
        if not years:
            return pd.DataFrame()
        bars = pl.concat(years).to_pandas()
        bars["date"] = pd.to_datetime(bars["date"])
        by_day = bars.pivot_table(
            index="date", columns="security_id", values="value", aggfunc="last"
        )
        return by_day.reindex(self._trading_days())

    def first_bar_dates(self) -> dict[int, date]:
        """First bar of each security in scope, also when it lies before the first year."""
        files = self._year_files()
        if not files:
            return {}
        bars = self._securities_in_scope(pl.scan_parquet(files, hive_partitioning=False))
        first_bars = bars.group_by("security_id").agg(pl.col("date").min())
        return dict(first_bars.collect(engine="streaming").iter_rows())

    # ----- internals -----

    def _year_files(self, first_year: int | None = None) -> list[Path]:
        """Existing year files in order.

        Walks the directories rather than using a glob pattern:
        ``pl.scan_parquet`` glob handling on Windows treats forward and
        back slashes inconsistently.
        """
        prices_dir = self._root / "prices_daily"
        if not prices_dir.exists():
            return []
        return [
            year_dir / "prices.parquet"
            for year_dir in sorted(prices_dir.glob("year=*"))
            if (first_year is None or int(year_dir.name.removeprefix("year=")) >= first_year)
            and (year_dir / "prices.parquet").exists()
        ]

    def _securities_in_scope(self, bars: pl.LazyFrame) -> pl.LazyFrame:
        if self._scope is None or self._scope.security_ids is None:
            return bars
        return bars.filter(pl.col("security_id").is_in(list(self._scope.security_ids)))

    def _trading_days(self) -> pd.DatetimeIndex:
        files = self._year_files(self._scope.first_year if self._scope else None)
        bars = pl.scan_parquet(files, hive_partitioning=False)
        days = bars.select(pl.col("date").unique().sort()).collect()
        return pd.DatetimeIndex(days["date"].to_pandas(), name="date")


class PricesStorage(PriceHistory):
    """Reader/writer for year-partitioned parquet bars; always the whole store.

    All methods are pure with respect to disk: no in-memory cache
    between calls, so a follow-up reader sees the freshest write.
    """

    def __init__(self, root: Path) -> None:
        super().__init__(root)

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
        years = (
            year.filter(pl.col("security_id") == security_id).collect()
            for year in self.scan_years()
        )
        frames = [bars for bars in years if bars.height > 0]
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
    per-call parquet open dominates wall time; preloading trades
    memory for two orders of magnitude fewer file opens. Give it a
    :class:`PriceHistory` narrowed to the backtest: the whole store
    is 25M bars.

    The interface is intentionally narrow: only ``read_security`` is
    implemented because that is what the engine and signal layer
    use. ``upsert_*`` methods are not provided — this adapter is
    read-only and meant for backtest runs.
    """

    def __init__(self, source: PriceHistory) -> None:
        self._cache: dict[int, pl.DataFrame] = {}
        # Streaming concat: read each year file once, append to the
        # per-security list, concat at the end.
        per_sid_parts: dict[int, list[pl.DataFrame]] = {}
        for year in source.scan_years():
            for (sid_value,), group in year.collect().group_by(["security_id"]):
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


__all__ = [
    "PRICES_SCHEMA",
    "PrefetchedPricesStorage",
    "PriceHistory",
    "PriceScope",
    "PricesStorage",
]
