"""Which share count a security has, given everything its issuer filed."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from equity_research.data.access.share_counts import latest_share_counts, select_share_counts

COVER, BALANCE, WEIGHTED = "shares_outstanding_cover", "shares_outstanding", "weighted_shares_basic"
Q2, Q3, YEAR_END = date(2024, 6, 30), date(2024, 9, 30), date(2023, 12, 31)
AUGUST, OCTOBER = date(2024, 8, 1), date(2024, 10, 30)

Fact = tuple[int, str, date, date, float]


def _facts(*rows: Fact) -> pd.DataFrame:
    return pd.DataFrame(
        rows, columns=["security_id", "metric", "period_end", "filing_date", "value"]
    )


def _issuers(ciks: dict[int, str | None]) -> pd.DataFrame:
    return pd.DataFrame({"security_id": list(ciks), "cik": list(ciks.values())})


def _counts(facts: pd.DataFrame, ciks: dict[int, str | None], as_of: date) -> dict[int, float]:
    return latest_share_counts(select_share_counts(facts, _issuers(ciks)), as_of)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param(
            [(1, WEIGHTED, Q3, OCTOBER, 98.0), (1, BALANCE, Q3, OCTOBER, 100.0)],
            100.0,
            id="balance sheet beats the period average",
        ),
        pytest.param(
            [(1, BALANCE, Q3, OCTOBER, 100.0), (1, COVER, date(2024, 10, 18), OCTOBER, 101.0)],
            101.0,
            id="cover page beats the balance sheet",
        ),
        pytest.param([(1, WEIGHTED, Q3, OCTOBER, 98.0)], 98.0, id="average is better than nothing"),
        pytest.param(
            [(1, BALANCE, Q3, OCTOBER, 200.0), (1, BALANCE, YEAR_END, OCTOBER, 100.0)],
            200.0,
            id="current balance, not the prior year-end shown beside it",
        ),
        pytest.param(
            [(1, BALANCE, YEAR_END, OCTOBER, 100.0), (1, BALANCE, Q3, OCTOBER, 200.0)],
            200.0,
            id="same filing stored in the other order",
        ),
        pytest.param(
            [(1, COVER, Q3, OCTOBER, 0.0), (1, BALANCE, Q3, OCTOBER, 100.0)],
            100.0,
            id="zero is a blank field, not a count",
        ),
        pytest.param(
            [(1, COVER, Q2, AUGUST, 90.0), (1, WEIGHTED, Q3, OCTOBER, 98.0)],
            98.0,
            id="a newer filing wins even with a weaker source",
        ),
    ],
)
def test_best_count_from_the_latest_filing(rows: list[Fact], expected: float) -> None:
    assert _counts(_facts(*rows), {1: "0000000001"}, date(2024, 12, 31)) == {1: expected}


def test_a_filing_is_known_only_after_its_filing_date() -> None:
    facts = _facts((1, COVER, Q2, AUGUST, 90.0), (1, COVER, Q3, OCTOBER, 95.0))

    assert _counts(facts, {1: "0000000001"}, AUGUST) == {}
    assert _counts(facts, {1: "0000000001"}, OCTOBER) == {1: 90.0}
    assert _counts(facts, {1: "0000000001"}, date(2024, 10, 31)) == {1: 95.0}


def test_every_share_class_of_an_issuer_gets_its_count() -> None:
    """The loader stores an issuer's facts on one of its securities (GOOG);
    the sibling class (GOOGL) must not look as if it had none."""
    facts = _facts((1, BALANCE, Q3, OCTOBER, 12_264.0), (3, BALANCE, Q3, OCTOBER, 50.0))
    ciks = {1: "0001652044", 2: "0001652044", 3: None, 4: None}

    assert _counts(facts, ciks, date(2024, 12, 31)) == {1: 12_264.0, 2: 12_264.0, 3: 50.0}
