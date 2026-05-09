"""Tests for :func:`get_rebalance_dates` and :class:`BacktestConfig`.

The trading-calendar dependency (``exchange_calendars``) is treated
as authoritative; tests pin the expected dates against the published
NYSE schedule for years that include the corner cases worth covering
(2020 quarter-ends fall on weekdays; 2024 March 29 = Good Friday;
2018 December 25 = Tuesday).
"""

from __future__ import annotations

from datetime import date

import pytest

from equity_research.backtester.scheduling import (
    BacktestConfig,
    get_rebalance_dates,
)


def test_default_config() -> None:
    cfg = BacktestConfig()
    assert cfg.rebalance_frequency == "monthly"
    assert cfg.execution_lag_days == 1


def test_monthly_dates_2024() -> None:
    """Twelve months → twelve last-trading-day dates in 2024."""
    dates = get_rebalance_dates(date(2024, 1, 1), date(2024, 12, 31), "monthly")
    assert len(dates) == 12
    assert all(d.year == 2024 for d in dates)
    assert [d.month for d in dates] == list(range(1, 13))
    # Spot-checks against the published NYSE calendar.
    assert dates[0] == date(2024, 1, 31)  # Wed
    # March 2024: 29th is Good Friday, 30/31 are weekend → last trading day is the 28th.
    assert dates[2] == date(2024, 3, 28)
    # November 29 (Fri) is the last trading day; the 30th is Saturday.
    assert dates[10] == date(2024, 11, 29)
    assert dates[11] == date(2024, 12, 31)


def test_quarterly_2020() -> None:
    """Four quarter-end dates; in 2020 every quarter-end day was a
    regular trading day."""
    dates = get_rebalance_dates(date(2020, 1, 1), date(2020, 12, 31), "quarterly")
    assert dates == [
        date(2020, 3, 31),
        date(2020, 6, 30),
        date(2020, 9, 30),
        date(2020, 12, 31),
    ]


def test_holiday_handling_pulls_back_to_prior_trading_day() -> None:
    """December 25, 2018 = Tuesday; the last trading day of December
    is December 31 (Monday). The market is closed Dec 25 and Jan 1."""
    dates = get_rebalance_dates(date(2018, 12, 1), date(2018, 12, 31), "monthly")
    assert dates == [date(2018, 12, 31)]

    # 2024-03-31 is Sunday; 03-29 is Good Friday; expected: 2024-03-28 (Thu).
    march = get_rebalance_dates(date(2024, 3, 1), date(2024, 3, 31), "monthly")
    assert march == [date(2024, 3, 28)]


def test_no_weekends_returned_at_any_frequency() -> None:
    for frequency in ("daily", "weekly", "monthly", "quarterly"):
        dates = get_rebalance_dates(
            date(2024, 1, 1),
            date(2024, 12, 31),
            frequency,
        )
        for d in dates:
            assert d.weekday() < 5, f"{frequency} returned weekend {d}"


def test_weekly_friday_default() -> None:
    """In a normal week the weekly date is Friday; during the
    Good-Friday week (March 25-29, 2024) it is Thursday March 28."""
    dates = get_rebalance_dates(date(2024, 3, 1), date(2024, 4, 30), "weekly")

    # Build a {(iso_year, iso_week): chosen_date} map for assertions.
    by_week = {(d.isocalendar().year, d.isocalendar().week): d for d in dates}

    # Week 9 (Feb 26-Mar 3) → Friday March 1.
    assert by_week[(2024, 9)] == date(2024, 3, 1)
    # Week 10 (Mar 4-10) → Friday March 8.
    assert by_week[(2024, 10)] == date(2024, 3, 8)
    # Good-Friday week: Mar 25-29; Friday is closed → Thursday Mar 28.
    assert by_week[(2024, 13)] == date(2024, 3, 28)
    # Week 14 (Apr 1-7) → Friday April 5.
    assert by_week[(2024, 14)] == date(2024, 4, 5)


def test_partial_month_handling() -> None:
    """``start`` and ``end`` mid-month: only return dates inside the
    window; never invent a partial-month synthetic boundary."""
    dates = get_rebalance_dates(date(2024, 3, 15), date(2024, 5, 15), "monthly")
    # March's last trading day (Mar 28, after Good Friday) falls inside
    # [Mar 15, May 15]; April's last (Apr 30) inside; May's last
    # (May 31) is outside the window so it should NOT appear.
    assert dates == [date(2024, 3, 28), date(2024, 4, 30)]


def test_daily_returns_every_session() -> None:
    """Daily frequency = every NYSE trading day, no more no less."""
    dates = get_rebalance_dates(date(2024, 1, 1), date(2024, 1, 31), "daily")
    # NYSE 2024-01: Jan 1 (closed New Year's), Jan 15 (closed MLK Day).
    # So 31 calendar days minus 8 weekend days minus 2 holidays = 21.
    assert len(dates) == 21
    assert dates[0] == date(2024, 1, 2)
    assert dates[-1] == date(2024, 1, 31)


def test_empty_window_returns_empty_list() -> None:
    """A window with no trading days (e.g. a single weekend) → []."""
    dates = get_rebalance_dates(date(2024, 1, 6), date(2024, 1, 7), "monthly")
    assert dates == []


def test_unknown_frequency_raises() -> None:
    with pytest.raises(AssertionError, match="unknown frequency"):
        get_rebalance_dates(
            date(2024, 1, 1),
            date(2024, 12, 31),
            "yearly",  # type: ignore[arg-type]
        )
