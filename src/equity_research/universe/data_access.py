"""Concrete :class:`UniverseDataAccess` adapter — Postgres + parquet.

Two implementations:

* :class:`UniverseDataReader` — per-security parquet reads at every
  ``list_candidates`` call. Simple; fine for SAMPLE_ROSTER scale.
* :class:`UniverseDataReaderPrefetched` — eagerly loads the entire
  ``prices_daily`` panel (close + volume) into memory once, then
  answers each call with vectorized as-of lookups. Necessary at
  full-universe scale (~6-8k securities x N rebalances) where the
  per-security read pattern is O(N x M) parquet opens.

PIT cutoff: every input is taken at or before ``as_of - 1 day``
(t-1 close). This includes:

* The bar used as ``close_t_minus_1`` (largest bar with
  ``date < as_of``).
* The 60-day window for ADV (60 trading days ending at t-1).
* The latest EDGAR ``shares_outstanding`` fact whose
  ``filing_date < as_of``.

``listing_first_bar`` is taken as the earliest bar in the security's
parquet history; it has no cutoff (it's a historical fact, not a
forward-looking signal).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import pandas as pd
import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import (
    FundamentalsFact,
    MetricDefinition,
    Security,
)
from equity_research.universe.rules import UniverseCandidate

_SHARES_METRIC = "shares_outstanding"
_ADV_WINDOW = 60  # trading days


class UniverseDataReader:
    """Concrete :class:`UniverseDataAccess` backed by Postgres + parquet."""

    def __init__(self, session: Session, storage: PricesStorage) -> None:
        self._session = session
        self._storage = storage

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:
        cutoff = as_of - timedelta(days=1)
        securities = self._fetch_alive_securities(as_of)
        shares_map = self._fetch_pit_shares(as_of)

        candidates: list[UniverseCandidate] = []
        for sec in securities:
            bars = self._storage.read_security(sec.security_id)
            close, adv = self._summarize_bars(bars, cutoff)
            first_bar = bars["date"][0] if not bars.is_empty() else None
            candidates.append(
                UniverseCandidate(
                    security_id=sec.security_id,
                    asset_type=sec.asset_type,
                    delisting_date=sec.delisting_date,
                    listing_first_bar=first_bar,
                    close_t_minus_1=close,
                    shares_outstanding=shares_map.get(sec.security_id),
                    adv_60d=adv,
                )
            )
        return candidates

    # ----- internals -----

    def _fetch_alive_securities(self, as_of: date) -> list[Security]:
        return list(
            self._session.scalars(
                sa.select(Security).where(
                    sa.or_(
                        Security.delisting_date.is_(None),
                        Security.delisting_date > as_of,
                    )
                )
            ).all()
        )

    def _fetch_pit_shares(self, as_of: date) -> dict[int, float]:
        """Latest ``shares_outstanding`` fact per security with
        ``filing_date < as_of``.

        Single SQL query; uses ``DISTINCT ON`` semantics expressed via
        a window-row-number subquery (portable enough across pg/sqlite
        even though our deploy is pg).
        """
        ranked = (
            sa.select(
                FundamentalsFact.security_id.label("security_id"),
                FundamentalsFact.value.label("value"),
                sa.func.row_number()
                .over(
                    partition_by=FundamentalsFact.security_id,
                    order_by=FundamentalsFact.filing_date.desc(),
                )
                .label("rn"),
            )
            .join(
                MetricDefinition,
                FundamentalsFact.metric_id == MetricDefinition.metric_id,
            )
            .where(MetricDefinition.name == _SHARES_METRIC)
            .where(FundamentalsFact.filing_date < as_of)
            .subquery()
        )
        rows = self._session.execute(
            sa.select(ranked.c.security_id, ranked.c.value).where(ranked.c.rn == 1)
        ).all()
        return {int(sid): float(value) for sid, value in rows}

    def _summarize_bars(
        self,
        bars: pl.DataFrame,
        cutoff: date,
    ) -> tuple[float | None, float | None]:
        """Extract (close at t-1, ADV over the 60-day window ending t-1)."""
        if bars.is_empty():
            return None, None
        before_cutoff = bars.filter(pl.col("date") <= cutoff).sort("date")
        if before_cutoff.is_empty():
            return None, None
        close = float(before_cutoff["close"][-1])
        window = before_cutoff.tail(_ADV_WINDOW)
        if window.height < _ADV_WINDOW:
            return close, None
        dollar_volumes: Iterable[float] = window.with_columns(
            (pl.col("close") * pl.col("volume").cast(pl.Float64)).alias("dv")
        )["dv"].to_list()
        adv = sum(dollar_volumes) / _ADV_WINDOW
        return close, adv


class UniverseDataReaderPrefetched:
    """Cache-backed :class:`UniverseDataAccess`.

    Loads every year file in the parquet store once at construction
    into wide DataFrames (close, volume) indexed by date with one
    column per ``security_id``. Each ``list_candidates`` call answers
    in O(N_securities) memory ops instead of O(N_securities x N_year_files)
    parquet opens.

    Memory: roughly 2 x ``n_securities x n_dates x 8`` bytes
    (close + volume). At full-universe scale (~6.7k cols x ~16k
    dates) that is around 1.7 GB — a one-shot cost vs hundreds of
    thousands of per-call parquet opens.

    Same PIT cutoff semantics as :class:`UniverseDataReader`: every
    input is taken at or before ``as_of - 1 day``.
    """

    def __init__(self, session: Session, storage: PricesStorage) -> None:
        self._session = session
        self._close_panel, self._volume_panel, self._first_bar_map = self._build_panels(storage)

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:
        cutoff = as_of - timedelta(days=1)
        ts_cutoff = pd.Timestamp(cutoff)
        securities = self._fetch_alive_securities(as_of)
        shares_map = self._fetch_pit_shares(as_of)

        if self._close_panel.empty:
            return []

        cutoff_idx = self._close_panel.index.searchsorted(ts_cutoff, side="right") - 1
        if cutoff_idx < 0:
            return []

        # Forward-filled close at cutoff and ADV over the trailing 60 trading days
        # ending at cutoff. Compute once per call, then look up per security.
        close_window = self._close_panel.iloc[: cutoff_idx + 1]
        close_at_cutoff = close_window.ffill().iloc[-1]
        window_start = max(0, cutoff_idx + 1 - _ADV_WINDOW)
        adv_slice_close = close_window.iloc[window_start:]
        adv_slice_volume = self._volume_panel.iloc[window_start : cutoff_idx + 1]
        if len(adv_slice_close) >= _ADV_WINDOW:
            dollar_volume = (adv_slice_close * adv_slice_volume.astype("float64")).mean()
        else:
            # Insufficient window; ADV undefined for this date.
            dollar_volume = pd.Series(dtype="float64")

        candidates: list[UniverseCandidate] = []
        for sec in securities:
            sid = sec.security_id
            close_val = close_at_cutoff.get(sid)
            close_t = (
                float(close_val)
                if close_val is not None and pd.notna(close_val)
                else None
            )
            adv_val = dollar_volume.get(sid) if not dollar_volume.empty else None
            adv_t = (
                float(adv_val)
                if adv_val is not None and pd.notna(adv_val)
                else None
            )
            candidates.append(
                UniverseCandidate(
                    security_id=sid,
                    asset_type=sec.asset_type,
                    delisting_date=sec.delisting_date,
                    listing_first_bar=self._first_bar_map.get(sid),
                    close_t_minus_1=close_t,
                    shares_outstanding=shares_map.get(sid),
                    adv_60d=adv_t,
                )
            )
        return candidates

    # ----- internals -----

    @staticmethod
    def _build_panels(
        storage: PricesStorage,
    ) -> tuple[pd.DataFrame, pd.DataFrame, dict[int, date]]:
        prices_dir = storage._root / "prices_daily"
        if not prices_dir.exists():
            return pd.DataFrame(), pd.DataFrame(), {}
        frames: list[pd.DataFrame] = []
        for year_dir in sorted(prices_dir.iterdir()):
            if not year_dir.is_dir() or not year_dir.name.startswith("year="):
                continue
            file_path = year_dir / "prices.parquet"
            if not file_path.exists():
                continue
            year_pl = pl.read_parquet(
                file_path,
                columns=["security_id", "date", "close", "volume"],
            )
            frames.append(year_pl.to_pandas())
        if not frames:
            return pd.DataFrame(), pd.DataFrame(), {}
        long_df = pd.concat(frames, ignore_index=True)
        long_df["date"] = pd.to_datetime(long_df["date"])
        long_df = long_df.sort_values(["security_id", "date"])
        first_bar = (
            long_df.groupby("security_id")["date"]
            .min()
            .apply(lambda ts: ts.date())
            .to_dict()
        )
        close_panel = long_df.pivot_table(
            index="date", columns="security_id", values="close", aggfunc="last"
        ).sort_index()
        volume_panel = long_df.pivot_table(
            index="date", columns="security_id", values="volume", aggfunc="last"
        ).sort_index()
        return close_panel, volume_panel, first_bar

    def _fetch_alive_securities(self, as_of: date) -> list[Security]:
        return list(
            self._session.scalars(
                sa.select(Security).where(
                    sa.or_(
                        Security.delisting_date.is_(None),
                        Security.delisting_date > as_of,
                    )
                )
            ).all()
        )

    def _fetch_pit_shares(self, as_of: date) -> dict[int, float]:
        ranked = (
            sa.select(
                FundamentalsFact.security_id.label("security_id"),
                FundamentalsFact.value.label("value"),
                sa.func.row_number()
                .over(
                    partition_by=FundamentalsFact.security_id,
                    order_by=FundamentalsFact.filing_date.desc(),
                )
                .label("rn"),
            )
            .join(MetricDefinition, FundamentalsFact.metric_id == MetricDefinition.metric_id)
            .where(MetricDefinition.name == _SHARES_METRIC)
            .where(FundamentalsFact.filing_date < as_of)
            .subquery()
        )
        rows = self._session.execute(
            sa.select(ranked.c.security_id, ranked.c.value).where(ranked.c.rn == 1)
        ).all()
        return {int(sid): float(value) for sid, value in rows}


__all__ = ["UniverseDataReader", "UniverseDataReaderPrefetched"]
