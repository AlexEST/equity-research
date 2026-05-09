"""Rebalance scheduling (step 5b).

Two pieces:

* :func:`get_rebalance_dates` — given a date range and a frequency,
  return the trading days on which the strategy generates new
  weights. The dates honour the NYSE trading calendar so weekends
  and US market holidays are never returned.
* :class:`BacktestConfig` — the immutable knobs the backtester
  carries. Frequency lives here, plus an ``execution_lag_days`` knob
  that the (future) execution layer reads when turning a t-close
  signal into a t+1-open trade.

Frequency semantics (per user spec 2026-05-09):

* ``"daily"`` — every trading day in the window.
* ``"weekly"`` — last trading day of each ISO calendar week. Friday in
  a normal week, Thursday during a Good-Friday week, etc.
* ``"monthly"`` — last trading day of each calendar month.
* ``"quarterly"`` — last trading day of March / June / September /
  December.

The trading calendar comes from ``exchange_calendars`` (XNYS); we do
not roll our own because the holiday set drifts (Juneteenth was added
in 2022, etc.) and a maintained library is the correct dependency.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import exchange_calendars as ec
import pandas as pd

RebalanceFrequency = Literal["daily", "weekly", "monthly", "quarterly"]
DEFAULT_CALENDAR = "XNYS"
_QUARTER_END_MONTHS: frozenset[int] = frozenset({3, 6, 9, 12})
# How far we widen the calendar query so that the last trading day of
# every period that the user's window touches is observable, even if
# that day itself sits outside the window. 95 days covers one full
# quarter on either side.
_PERIOD_OVERSCAN = timedelta(days=95)


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    """Immutable backtester knobs.

    ``rebalance_frequency`` drives the date schedule.
    ``execution_lag_days`` is the gap between the bar that produces a
    signal and the bar that fills the resulting trade — default 1
    (signal at t close, fill at t+1 open). The scheduling module only
    stores this; the execution layer reads it when wiring fills.
    """

    rebalance_frequency: RebalanceFrequency = "monthly"
    execution_lag_days: int = 1


def get_rebalance_dates(
    start: date,
    end: date,
    frequency: RebalanceFrequency,
    *,
    calendar_name: str = DEFAULT_CALENDAR,
) -> list[date]:
    """Return the rebalance dates inside ``[start, end]`` (inclusive).

    Empty list if the window contains no trading days.

    The function never returns a non-trading day; if the calendar's
    period boundary (e.g. last day of month) is a weekend or a
    holiday, the prior trading day is returned instead.
    """
    cal = ec.get_calendar(calendar_name)

    if frequency == "daily":
        sessions = cal.sessions_in_range(pd.Timestamp(start), pd.Timestamp(end))
        return [_to_date(ts) for ts in sessions]

    # For period-end frequencies we expand the calendar query so the
    # *true* period-end always sits inside the queried window, then we
    # filter the resulting picks back to ``[start, end]``. This makes
    # partial-window inputs DTRT: we never invent a synthetic
    # boundary at ``end`` itself when ``end`` is mid-period.
    expanded_start = pd.Timestamp(start - _PERIOD_OVERSCAN)
    expanded_end = pd.Timestamp(end + _PERIOD_OVERSCAN)
    sessions = cal.sessions_in_range(expanded_start, expanded_end)
    if len(sessions) == 0:
        return []

    if frequency == "monthly":
        candidates = _last_per_period(sessions, lambda ts: (ts.year, ts.month))
    elif frequency == "quarterly":
        quarter_sessions = [ts for ts in sessions if ts.month in _QUARTER_END_MONTHS]
        candidates = _last_per_period(quarter_sessions, lambda ts: (ts.year, ts.month))
    elif frequency == "weekly":
        candidates = _last_per_period(
            sessions,
            lambda ts: (ts.isocalendar().year, ts.isocalendar().week),
        )
    else:
        raise AssertionError(f"unknown frequency: {frequency!r}")

    return [d for d in candidates if start <= d <= end]


def _last_per_period(
    sessions: list[pd.Timestamp] | pd.DatetimeIndex,
    key_fn: Callable[[pd.Timestamp], tuple[int, int]],
) -> list[date]:
    """Pick the maximum (latest) timestamp per ``key_fn(ts)`` group.

    Returns the picks in ascending key order, converted to
    ``datetime.date``.
    """
    grouped: dict[tuple[int, int], pd.Timestamp] = {}
    for ts in sessions:
        key = key_fn(ts)
        prev = grouped.get(key)
        if prev is None or ts > prev:
            grouped[key] = ts
    return [_to_date(grouped[k]) for k in sorted(grouped)]


def _to_date(ts: pd.Timestamp) -> date:
    """``pd.Timestamp`` → ``datetime.date`` without tz round-tripping issues."""
    return date(ts.year, ts.month, ts.day)


__all__ = [
    "DEFAULT_CALENDAR",
    "BacktestConfig",
    "RebalanceFrequency",
    "get_rebalance_dates",
]
