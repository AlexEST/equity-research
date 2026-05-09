"""12-1 month cross-sectional momentum signal.

Score for security ``i`` at ``as_of``:

    score_i = adj_close_i[as_of - 1m] / adj_close_i[as_of - 12m] - 1

Convention: the most recent month is **skipped** to dodge short-term
reversal effects, hence "12-1" (Jegadeesh & Titman 1993; Carhart UMD).

Implementation reads ``adjusted_close`` from the parquet store
(``PricesStorage``) and looks up:

* ``recent_close = latest bar with date <= as_of - 21 trading days``
* ``base_close   = latest bar with date <= as_of - 252 trading days``

A security with insufficient history (no bar at or before either
cutoff) is dropped from the resulting Series; the engine handles
missing keys as zero weight.

Why parquet (not raw vendor adj at runtime): the parquet column is the
authoritative ``adjusted_close`` after step 4b — it absorbs splits and
dividends consistently with the rest of the backtester. Re-fetching
from EODHD on every rebalance would be slow and would risk vendor
re-adjustment between the bar load and the signal compute.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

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


__all__ = ["Momentum12_1"]
