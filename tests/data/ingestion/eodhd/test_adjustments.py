"""Unit tests for the CRSP-style backward-adjustment math.

Each scenario builds a tiny synthetic price series, applies a known
event, and asserts the recomputed adjusted close matches the
hand-computed expectation.
"""

from __future__ import annotations

from datetime import date

import polars as pl
import pytest

from equity_research.data.ingestion.eodhd.adjustments import (
    CorporateActionEvent,
    recompute_adjusted_close,
)
from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA


def _bars(rows: list[tuple[date, float]]) -> pl.DataFrame:
    n = len(rows)
    return pl.DataFrame(
        {
            "security_id": [1] * n,
            "ticker": ["X"] * n,
            "date": [r[0] for r in rows],
            "open": [r[1] for r in rows],
            "high": [r[1] for r in rows],
            "low": [r[1] for r in rows],
            "close": [r[1] for r in rows],
            "volume": [1000] * n,
            "adjusted_close": [r[1] for r in rows],
        },
        schema=PRICES_SCHEMA,
    )


def test_no_events_leaves_close_unchanged() -> None:
    bars = _bars([(date(2024, 1, 2), 100.0), (date(2024, 1, 3), 101.0)])
    result = recompute_adjusted_close(bars, events=[])
    assert result["adjusted_close"].to_list() == [100.0, 101.0]


def test_4_for_1_split_halves_then_quarters_pre_event_close() -> None:
    """4-for-1 split on 2024-01-04 → bars before the split get factor 0.25."""
    bars = _bars(
        [
            (date(2024, 1, 2), 400.0),
            (date(2024, 1, 3), 408.0),
            (date(2024, 1, 4), 102.0),  # ex-date close
            (date(2024, 1, 5), 103.0),
        ]
    )
    events = [
        CorporateActionEvent(
            effective_date=date(2024, 1, 4),
            action_type="stock_split",
            ratio_to=4.0,
            ratio_from=1.0,
        )
    ]
    result = recompute_adjusted_close(bars, events=events)
    adj = result["adjusted_close"].to_list()
    assert adj[0] == pytest.approx(100.0)  # 400 * 0.25
    assert adj[1] == pytest.approx(102.0)  # 408 * 0.25
    assert adj[2] == pytest.approx(102.0)  # ex-date itself: factor 1.0
    assert adj[3] == pytest.approx(103.0)


def test_cash_dividend_uses_pre_event_close() -> None:
    """$1 cash dividend on 2024-01-04 with pre-event close 100 → factor 0.99."""
    bars = _bars(
        [
            (date(2024, 1, 2), 100.0),
            (date(2024, 1, 3), 100.0),  # the bar immediately before the ex-date
            (date(2024, 1, 4), 99.0),
            (date(2024, 1, 5), 99.5),
        ]
    )
    events = [
        CorporateActionEvent(
            effective_date=date(2024, 1, 4),
            action_type="cash_dividend",
            amount=1.0,
        )
    ]
    result = recompute_adjusted_close(bars, events=events)
    adj = result["adjusted_close"].to_list()
    assert adj[0] == pytest.approx(99.0)  # 100 * 0.99
    assert adj[1] == pytest.approx(99.0)  # 100 * 0.99
    assert adj[2] == pytest.approx(99.0)
    assert adj[3] == pytest.approx(99.5)


def test_split_then_dividend_compounds_factors() -> None:
    """4-for-1 split then $0.25 dividend (pre-div close = 25.0) → product."""
    bars = _bars(
        [
            (date(2024, 1, 2), 400.0),
            (date(2024, 1, 3), 100.0),  # post-split
            (date(2024, 1, 4), 25.0),  # pre-div close
            (date(2024, 1, 5), 24.75),
        ]
    )
    events = [
        CorporateActionEvent(
            effective_date=date(2024, 1, 3),
            action_type="stock_split",
            ratio_to=4.0,
            ratio_from=1.0,
        ),
        CorporateActionEvent(
            effective_date=date(2024, 1, 5),
            action_type="cash_dividend",
            amount=0.25,
        ),
    ]
    result = recompute_adjusted_close(bars, events=events)
    adj = result["adjusted_close"].to_list()
    # Bar at 2024-01-02 should be adjusted by both: 0.25 (split) * 0.99 (div) = 0.2475
    assert adj[0] == pytest.approx(400.0 * 0.25 * 0.99)
    # Bar at 2024-01-03 is the split ex-date: split factor doesn't apply,
    # only the future dividend does (close_pre_div=25).
    assert adj[1] == pytest.approx(100.0 * 0.99)
    # Bar at 2024-01-04 only gets the dividend factor.
    assert adj[2] == pytest.approx(25.0 * 0.99)
    # Bar at 2024-01-05 is the dividend ex-date itself: no factor.
    assert adj[3] == pytest.approx(24.75)


def test_event_before_first_bar_is_skipped() -> None:
    """A dividend whose ex-date precedes our earliest bar can't be applied."""
    bars = _bars([(date(2024, 1, 10), 100.0), (date(2024, 1, 11), 101.0)])
    events = [
        CorporateActionEvent(
            effective_date=date(2024, 1, 5),
            action_type="cash_dividend",
            amount=1.0,
        )
    ]
    result = recompute_adjusted_close(bars, events=events)
    assert result["adjusted_close"].to_list() == [100.0, 101.0]


def test_empty_bars_returns_empty() -> None:
    result = recompute_adjusted_close(pl.DataFrame(schema=PRICES_SCHEMA), events=[])
    assert result.is_empty()


def test_split_with_zero_ratio_to_raises() -> None:
    bars = _bars([(date(2024, 1, 2), 100.0)])
    bad_event = [
        CorporateActionEvent(
            effective_date=date(2024, 1, 3),
            action_type="stock_split",
            ratio_to=0.0,
            ratio_from=1.0,
        )
    ]
    with pytest.raises(ValueError, match="zero ratio_to"):
        recompute_adjusted_close(bars, events=bad_event)
