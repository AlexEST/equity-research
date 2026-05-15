"""Low-volatility (252-day realised volatility) signal.

Score for security ``i`` at ``as_of``:

    score_i = -1 * stdev(daily_returns_i over trailing 252 trading days)

The negation flips the sign so that the **lowest-volatility** names get
the **highest** scores — making this drop into the same top-decile /
top-and-bottom-decile constructors as a "buy the top score" factor
without any constructor-side awareness of the sign convention.

Returns are computed from ``adjusted_close`` pct-change. Raw ``close``
would inflate the volatility number on split days (the price jumps
discontinuously); the vendor's adjusted_close absorbs splits and
dividends so the daily-return series is continuous across corporate
actions.

Two implementations:

* :class:`LowVol252` — per-security parquet reads at signal-compute
  time. Simple; fine for SAMPLE_ROSTER scale.
* :class:`LowVol252Prefetched` — eagerly loads the whole adjusted_close
  panel once, computes a rolling 252-day std panel, and answers each
  rebalance with a vectorised as-of lookup. Memory cost is the same
  shape as :class:`Momentum12_1Prefetched`; the two signals can run
  side-by-side from independent panels at top-1000-universe scale
  (~30-50 MB each).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
import polars as pl

from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.logging import get_logger

_log = get_logger(__name__)

# 252 trading days ~ 12 calendar months. We use a 365-day calendar
# lookback so the trailing-window slice can be sized without consulting
# a calendar service; downstream code keeps only the latest 252
# returns from that window.
_VOL_TRADING_DAYS = 252
_LOOKBACK_CALENDAR_DAYS = 400
_MIN_RETURNS_REQUIRED = 200  # accept some gaps; reject if fewer


@dataclass(frozen=True, slots=True)
class LowVol252:
    """Callable signal: ``LowVol252(storage)(as_of, universe)``.

    Reads each security's parquet history at compute time; suitable
    for small universes. Returns the negated standard deviation of
    daily ``adjusted_close`` pct-change over the trailing
    ``vol_window`` trading days. Higher score = lower vol.
    """

    storage: PricesStorage
    vol_window: int = _VOL_TRADING_DAYS
    lookback_days: int = _LOOKBACK_CALENDAR_DAYS
    min_returns_required: int = _MIN_RETURNS_REQUIRED

    def __call__(self, as_of: date, universe: set[int]) -> pd.Series:
        if not universe:
            return pd.Series(dtype="float64", name="low_vol_252")

        cutoff = as_of - timedelta(days=1)  # PIT: as-of bar excluded
        window_start = as_of - timedelta(days=self.lookback_days)

        scores: dict[int, float] = {}
        skipped = 0
        for security_id in universe:
            history = self.storage.read_security(int(security_id))
            if history.is_empty():
                skipped += 1
                continue
            sliced = history.filter(
                (pl.col("date") >= window_start) & (pl.col("date") <= cutoff)
            ).sort("date")
            if sliced.height < self.min_returns_required:
                skipped += 1
                continue
            closes = sliced["adjusted_close"].to_numpy().astype(float)
            returns = np.diff(closes) / closes[:-1]
            tail = returns[-self.vol_window :]
            if tail.size < self.min_returns_required:
                skipped += 1
                continue
            std = float(tail.std(ddof=1))
            if not np.isfinite(std) or std == 0.0:
                skipped += 1
                continue
            scores[int(security_id)] = -std

        _log.debug(
            "signals.low_vol_252.computed",
            as_of=as_of.isoformat(),
            universe_size=len(universe),
            scored=len(scores),
            dropped=skipped,
        )
        if not scores:
            return pd.Series(dtype="float64", name="low_vol_252")
        series = pd.Series(scores, name="low_vol_252", dtype="float64")
        series.index.name = "security_id"
        return series


class LowVol252Prefetched:
    """Cache-backed low-vol signal.

    Builds the full adjusted_close panel once, computes daily returns
    and a trailing-``vol_window`` rolling-std panel, then answers each
    call with a vectorised as-of lookup. The rolling-std panel is
    persisted in memory; a per-rebalance call is O(N_securities) array
    access.

    The rolling std uses ``ddof=1``. NaN handling: missing bars (e.g.
    securities listed mid-window) propagate to NaN in the rolling
    output; downstream constructors drop NaN scores. We require at
    least :data:`_MIN_RETURNS_REQUIRED` non-NaN observations in the
    window before publishing a score — the rolling-std minimum samples
    setting enforces that.
    """

    def __init__(
        self,
        storage: PricesStorage,
        *,
        vol_window: int = _VOL_TRADING_DAYS,
        min_returns_required: int = _MIN_RETURNS_REQUIRED,
    ) -> None:
        self.vol_window = vol_window
        self.min_returns_required = min_returns_required
        self._panel = self._build_panel(storage)
        if self._panel.empty:
            self._vol_panel = pd.DataFrame()
        else:
            returns = self._panel.pct_change()
            self._vol_panel = returns.rolling(
                window=vol_window,
                min_periods=min_returns_required,
            ).std(ddof=1)
        _log.info(
            "signals.low_vol_252.prefetched",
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
        if not universe or self._vol_panel.empty:
            return pd.Series(dtype="float64", name="low_vol_252")
        cutoff = pd.Timestamp(as_of - timedelta(days=1))
        cutoff_idx = self._vol_panel.index.searchsorted(cutoff, side="right") - 1
        if cutoff_idx < 0:
            return pd.Series(dtype="float64", name="low_vol_252")

        cols = [sid for sid in universe if sid in self._vol_panel.columns]
        if not cols:
            return pd.Series(dtype="float64", name="low_vol_252")

        row = self._vol_panel[cols].iloc[cutoff_idx]
        # Negate so the lowest-vol names get the highest scores; this
        # is the convention that lets the existing top-decile
        # constructor pick "the best" without sign-awareness.
        scores = (-row).dropna()
        # Defensive: drop zero-vol degenerate cases (e.g. a security
        # that didn't trade for the entire window).
        scores = scores[scores != 0.0]
        scores.index.name = "security_id"
        scores.name = "low_vol_252"
        return scores.astype("float64")


__all__ = ["LowVol252", "LowVol252Prefetched"]
