"""Market cap of every security on every day, from prices and share counts."""

from __future__ import annotations

from datetime import date

import pandas as pd

from equity_research.data.factors.mcap_panel import MCapPanel

_DAYS = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])


def _panel() -> MCapPanel:
    closes = pd.DataFrame({1: [10.0, 11.0, 12.0, 13.0], 2: [5.0, 5.0, None, 6.0]}, index=_DAYS)
    counts = pd.DataFrame(
        [(1, "2023-11-01", 100.0), (2, "2023-12-01", 1_000.0), (1, "2024-01-04", 200.0)],
        columns=["security_id", "known_on", "value"],
    )
    counts["known_on"] = pd.to_datetime(counts["known_on"])
    return MCapPanel.from_prices_and_counts(closes, counts)


def test_a_count_lasts_until_the_issuer_files_again() -> None:
    """Security 1 filed in November and security 2 in December: the later
    filing of one must not erase the count of the other."""
    assert _panel().lookup(date(2024, 1, 3), [1, 2]) == {1: 1_000.0, 2: 5_000.0}


def test_cap_uses_only_what_was_known_before_the_day() -> None:
    panel = _panel()

    # On the filing day itself neither the new count nor that close is known.
    assert panel.lookup(date(2024, 1, 4), [1]) == {1: 1_100.0}
    assert panel.lookup(date(2024, 1, 5), [1]) == {1: 2_400.0}


def test_a_day_without_a_trade_keeps_the_last_price() -> None:
    assert _panel().lookup(date(2024, 1, 5), [2]) == {2: 5_000.0}


def test_unknown_securities_and_dates_before_the_data_have_no_cap() -> None:
    assert _panel().lookup(date(2024, 1, 5), [99]) == {}
    assert _panel().lookup(date(2024, 1, 2), [1]) == {}
