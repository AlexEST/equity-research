"""CRSP-style backward adjustment of close prices.

The adjusted close at bar ``t`` is::

    adj_close[t] = close[t] * ∏ f_e

over corporate-action events ``e`` whose effective_date is **strictly
greater** than ``t.date``. Per-event factors:

* **stock_split** with ratio ``ratio_to / ratio_from`` (e.g. 4-for-1
  has ``ratio_to=4``, ``ratio_from=1``)::

      f = ratio_from / ratio_to    # 1/4 for a 4-for-1

* **cash_dividend** with amount ``D`` and pre-event close ``P``::

      f = 1 - D / P

  where ``P`` is the close of the trading day immediately preceding
  the dividend's effective (ex-) date.

Bars whose date equals ``effective_date`` of a CA do **not** receive
the corresponding factor — by convention the ex-date itself already
trades at the post-event price.

Edge cases:

* Cash dividend whose ex-date predates the issuer's earliest bar:
  the factor cannot be computed (no pre-event close); it is silently
  skipped and the caller is expected to log a data-quality flag if
  this matters.
* Pre-event close of zero: factor pinned to 1.0 (defensive against
  bad data; in practice this would itself be a data-quality flag).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import polars as pl


@dataclass(frozen=True, slots=True)
class CorporateActionEvent:
    """Minimal CA representation needed for adjustment math.

    The full ``corporate_actions`` row carries more (knowable_date,
    payload, source); for adjustment we only need type + effective_date
    + the per-type numeric inputs.
    """

    effective_date: date
    action_type: str  # "stock_split" or "cash_dividend"
    ratio_to: float | None = None  # split numerator
    ratio_from: float | None = None  # split denominator
    amount: float | None = None  # cash dividend per share (raw / unadjusted)


def recompute_adjusted_close(
    bars: pl.DataFrame,
    events: list[CorporateActionEvent],
) -> pl.DataFrame:
    """Return ``bars`` with the ``adjusted_close`` column overwritten.

    ``bars`` must contain at least ``date`` (Date) and ``close``
    (Float64) columns; other columns pass through unchanged. The
    returned frame preserves the input column order.

    The implementation walks bars in reverse chronological order with a
    cumulative factor; complexity is O(N + M) where N = len(bars), M =
    len(events).
    """
    if bars.is_empty():
        return bars

    sorted_bars = bars.sort("date")
    dates = sorted_bars["date"].to_list()
    closes = sorted_bars["close"].to_list()
    n = len(dates)

    events_desc = sorted(events, key=lambda e: e.effective_date, reverse=True)

    factors_for_sorted = [1.0] * n
    cumulative = 1.0
    ev_idx = 0

    for i in range(n - 1, -1, -1):
        bar_date = dates[i]
        # Apply every event whose effective_date is > bar_date and that
        # we haven't applied yet (events_desc is in descending order, so
        # we just walk forward through it).
        while ev_idx < len(events_desc) and events_desc[ev_idx].effective_date > bar_date:
            ev = events_desc[ev_idx]
            f = _event_factor(ev, pre_event_close=closes[i])
            cumulative *= f
            ev_idx += 1
        factors_for_sorted[i] = cumulative

    adjusted = [closes[i] * factors_for_sorted[i] for i in range(n)]
    sorted_bars = sorted_bars.with_columns(pl.Series("adjusted_close", adjusted))

    # Restore the original row order if the input wasn't already sorted.
    if bars["date"].to_list() != dates:
        sorted_bars = sorted_bars.sort("date")
    return sorted_bars.select(bars.columns)


def _event_factor(event: CorporateActionEvent, *, pre_event_close: float) -> float:
    if event.action_type == "stock_split":
        if event.ratio_to is None or event.ratio_from is None:
            raise ValueError(f"split event missing ratio: {event!r}")
        if event.ratio_to == 0:
            raise ValueError(f"split event has zero ratio_to: {event!r}")
        return event.ratio_from / event.ratio_to
    if event.action_type == "cash_dividend":
        if event.amount is None:
            raise ValueError(f"cash_dividend missing amount: {event!r}")
        if pre_event_close == 0:
            return 1.0
        return 1.0 - event.amount / pre_event_close
    raise ValueError(f"unsupported action_type for adjustment: {event.action_type!r}")


__all__ = ["CorporateActionEvent", "recompute_adjusted_close"]
