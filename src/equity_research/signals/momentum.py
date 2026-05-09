"""12-1 month cross-sectional momentum signal.

Score for security ``i`` at ``as_of``:

    score_i = adj_close_i[as_of - 1m] / adj_close_i[as_of - 12m] - 1

Convention: the most recent month is **skipped** to dodge short-term
reversal effects, hence "12-1" (Jegadeesh & Titman 1993; Carhart UMD).

Two implementations:

* :class:`Momentum12_1` — reads each security's parquet history at
  signal-compute time. Simple; fine for SAMPLE_ROSTER scale.
* :class:`Momentum12_1Prefetched` — eagerly loads the entire
  ``prices_daily`` panel into memory once, then answers each
  rebalance with a vectorized lookup. Necessary at full-universe
  scale (~7k+ securities x 180 rebalances) where per-call reads
  would be O(N x M) parquet opens.

Why parquet (not raw vendor adj at runtime): the parquet column is the
authoritative ``adjusted_close`` after step 4b — it absorbs splits and
dividends consistently with the rest of the backtester.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
import polars as pl

from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.logging import get_logger

_log = get_logger(__name__)

# 21 trading days ~ 1 calendar month; 252 trading days ~ 12 calendar
# months. Calendar offsets keep the math simple and let us look up
# a bar with ``date <= cutoff`` without consulting a calendar service.
_SKIP_CALENDAR_DAYS = 30
_LOOKBACK_CALENDAR_DAYS = 365


@dataclass(frozen=True, slots=True)
class Momentum12_1:  # noqa: N801 — canonical factor name in the literature
    """Callable signal: ``Momentum12_1(storage)(as_of, universe)``."""

    storage: PricesStorage
    skip_days: int = _SKIP_CALENDAR_DAYS
    lookback_days: int = _LOOKBACK_CALENDAR_DAYS

    def __call__(self, as_of: date, universe: set[int]) -> pd.Series:
        if not universe:
            return pd.Series(dtype="float64", name="momentum_12_1")

        recent_cutoff = as_of - timedelta(days=self.skip_days)
        base_cutoff = as_of - timedelta(days=self.lookback_days)

        scores: dict[int, float] = {}
        skipped_no_history = 0

        for security_id in universe:
            history = self.storage.read_security(int(security_id))
            if history.is_empty():
                skipped_no_history += 1
                continue
            recent = _close_at_or_before(history, recent_cutoff)
            base = _close_at_or_before(history, base_cutoff)
            if recent is None or base is None or base == 0.0:
                skipped_no_history += 1
                continue
            scores[int(security_id)] = recent / base - 1.0

        _log.debug(
            "signals.momentum_12_1.computed",
            as_of=as_of.isoformat(),
            universe_size=len(universe),
            scored=len(scores),
            dropped_no_history=skipped_no_history,
        )
        if not scores:
            return pd.Series(dtype="float64", name="momentum_12_1")
        series = pd.Series(scores, name="momentum_12_1", dtype="float64")
        series.index.name = "security_id"
        return series


def _close_at_or_before(history: pd.DataFrame, cutoff: date) -> float | None:
    """Latest ``adjusted_close`` on or before ``cutoff`` (None if no
    prior bar). Reads polars history, returns float for arithmetic."""
    sliced = history.filter(history["date"] <= cutoff).sort("date").tail(1)
    if sliced.is_empty():
        return None
    return float(sliced["adjusted_close"][0])


class Momentum12_1Prefetched:  # noqa: N801 — canonical factor name
    """Cache-backed 12-1 momentum.

    Loads every year file in the parquet store once, builds a wide
    DataFrame indexed by date with one column per ``security_id``
    holding ``adjusted_close`` values, then answers each call by
    vectorized ``asof`` lookup. Memory cost is roughly
    ``n_securities x n_trading_days x 8 bytes``; at full-universe
    scale (~24k securities x 17y x 252d) this is around 7 GB —
    expensive, but a one-shot cost vs. millions of per-call parquet
    opens.

    Use this when running validation over the full US universe;
    ``Momentum12_1`` is the right choice for SAMPLE_ROSTER smoke
    tests.
    """

    def __init__(
        self,
        storage: PricesStorage,
        *,
        skip_days: int = _SKIP_CALENDAR_DAYS,
        lookback_days: int = _LOOKBACK_CALENDAR_DAYS,
    ) -> None:
        self.skip_days = skip_days
        self.lookback_days = lookback_days
        self._panel = self._build_panel(storage)
        _log.info(
            "signals.momentum_12_1.prefetched",
            n_securities=self._panel.shape[1] if not self._panel.empty else 0,
            n_dates=self._panel.shape[0] if not self._panel.empty else 0,
        )

    @staticmethod
    def _build_panel(storage: PricesStorage) -> pd.DataFrame:
        prices_dir = storage._root / "prices_daily"
        if not prices_dir.exists():
            return pd.DataFrame()
        frames: list[pd.DataFrame] = []
        for year_dir in sorted(prices_dir.iterdir()):
            if not year_dir.is_dir() or not year_dir.name.startswith("year="):
                continue
            file_path = year_dir / "prices.parquet"
            if not file_path.exists():
                continue
            year_pl = pl.read_parquet(
                file_path,
                columns=["security_id", "date", "adjusted_close"],
            )
            frames.append(year_pl.to_pandas())
        if not frames:
            return pd.DataFrame()
        long_df = pd.concat(frames, ignore_index=True)
        long_df["date"] = pd.to_datetime(long_df["date"])
        return long_df.pivot_table(
            index="date",
            columns="security_id",
            values="adjusted_close",
            aggfunc="last",
        ).sort_index()

    def __call__(self, as_of: date, universe: set[int]) -> pd.Series:
        if not universe or self._panel.empty:
            return pd.Series(dtype="float64", name="momentum_12_1")
        recent_cutoff = pd.Timestamp(as_of - timedelta(days=self.skip_days))
        base_cutoff = pd.Timestamp(as_of - timedelta(days=self.lookback_days))

        cols = [sid for sid in universe if sid in self._panel.columns]
        if not cols:
            return pd.Series(dtype="float64", name="momentum_12_1")
        sub = self._panel[cols]

        recent_idx = sub.index.searchsorted(recent_cutoff, side="right") - 1
        base_idx = sub.index.searchsorted(base_cutoff, side="right") - 1
        if recent_idx < 0 or base_idx < 0:
            return pd.Series(dtype="float64", name="momentum_12_1")

        recent_row = sub.iloc[recent_idx]
        base_row = sub.iloc[base_idx]
        # Per-security forward-fill: the picked rows can carry NaN if
        # that security wasn't trading at that exact date. Fall back
        # to the last non-NaN value at or before the cutoff.
        recent_row = sub.loc[: sub.index[recent_idx]].ffill().iloc[-1]
        base_row = sub.loc[: sub.index[base_idx]].ffill().iloc[-1]

        scores = (recent_row / base_row - 1.0).dropna()
        scores.index.name = "security_id"
        scores.name = "momentum_12_1"
        return scores.astype("float64")


__all__ = ["Momentum12_1", "Momentum12_1Prefetched"]
