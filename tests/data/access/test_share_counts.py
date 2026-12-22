"""Which share count a security has, given everything its issuer filed."""

from __future__ import annotations

from datetime import date, timedelta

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


def _splits(*rows: tuple[int, date, float]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["security_id", "effective_date", "ratio"])


def _counts(
    facts: pd.DataFrame,
    ciks: dict[int, str | None],
    as_of: date,
    splits: pd.DataFrame | None = None,
) -> dict[int, float]:
    known_splits = _splits() if splits is None else splits
    return latest_share_counts(select_share_counts(facts, _issuers(ciks), known_splits), as_of)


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
            [
                (1, BALANCE, Q3, OCTOBER, 200.0),
                (1, BALANCE, YEAR_END, OCTOBER, 100.0),
                (1, WEIGHTED, Q3, OCTOBER, 150.0),
            ],
            200.0,
            id="current balance, not the prior year-end shown beside it",
        ),
        pytest.param(
            [
                (1, WEIGHTED, Q3, OCTOBER, 150.0),
                (1, BALANCE, YEAR_END, OCTOBER, 100.0),
                (1, BALANCE, Q3, OCTOBER, 200.0),
            ],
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
        pytest.param(
            [
                (1, COVER, Q3, OCTOBER, 81e12),
                (1, WEIGHTED, Q3, OCTOBER, 81.5e6),
                (1, COVER, Q2, AUGUST, 82e6),
                (1, WEIGHTED, Q2, AUGUST, 82e6),
            ],
            81.5e6,
            id="a cover page in the wrong unit loses to the period average",
        ),
        pytest.param(
            [
                (1, COVER, Q3, OCTOBER, 81e12),
                (1, COVER, Q2, AUGUST, 82e6),
                (1, COVER, YEAR_END, date(2024, 2, 1), 83e6),
            ],
            82e6,
            id="with nothing else in the filing, the previous count stands",
        ),
        pytest.param(
            [
                (1, COVER, Q3, OCTOBER, 1_370e6),
                (1, WEIGHTED, Q3, OCTOBER, 1_375e6),
                (1, COVER, Q2, AUGUST, 27.4e6),
                (1, WEIGHTED, Q2, AUGUST, 27.5e6),
            ],
            1_370e6,
            id="a 50-for-1 split is not a unit error",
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
    facts = _facts((1, COVER, Q3, OCTOBER, 12_264.0), (3, COVER, Q3, OCTOBER, 50.0))
    ciks = {1: "0001652044", 2: "0001652044", 3: None, 4: None}

    assert _counts(facts, ciks, date(2024, 12, 31)) == {1: 12_264.0, 2: 12_264.0, 3: 50.0}


def test_foreign_filers_have_no_count() -> None:
    """A 20-F counts ordinary shares while the US price is per depositary
    share. The parser keeps only its balance-sheet number, once a year; nor
    are the depositary issuers on 10-K used."""
    foreign, beigene = "0001094517", "0001651308"
    facts = _facts(
        (1, BALANCE, date(2022, 12, 31), date(2023, 4, 20), 13.1e9),
        (1, BALANCE, YEAR_END, date(2024, 4, 18), 13.0e9),
        (2, COVER, Q3, OCTOBER, 1.38e9),
    )

    assert _counts(facts, {1: foreign, 2: beigene}, date(2024, 12, 31)) == {}


def test_a_quarterly_filer_with_only_a_balance_count_is_not_foreign() -> None:
    """Alphabet splits its cover count by share class, which EDGAR's flat
    export drops, so for years its balance sheet was the only source."""
    facts = _facts(
        (1, BALANCE, Q2, AUGUST, 12_300.0),
        (1, BALANCE, Q3, OCTOBER, 12_264.0),
        (2, COVER, Q3, OCTOBER, 50.0),
    )

    counts = _counts(facts, {1: "0001652044", 2: "0000000002"}, date(2024, 12, 31))
    assert counts == {1: 12_264.0, 2: 50.0}


def test_a_repeated_unit_error_is_outvoted_by_earlier_filings() -> None:
    """Lamar filed six reports in a row with its average 1,000 times too high."""
    quarter_ends = [stamp.date() for stamp in pd.date_range("2010-06-30", periods=16, freq="QE")]
    filed = [
        (1, WEIGHTED, end, end + timedelta(days=40), 93e6 if number < 10 else 93e9)
        for number, end in enumerate(quarter_ends)
    ]

    assert _counts(_facts(*filed), {1: "0001090425"}, date(2014, 12, 31)) == {1: 93e6}


@pytest.mark.parametrize(
    ("cover", "expected"),
    [
        pytest.param(20.6e6, 206e6, id="a digit lost on the cover (NetApp, 10-Q of 2024-02)"),
        pytest.param(1_388e6, 1_388e6, id="a merger after the period end (Keurig Dr Pepper)"),
    ],
)
def test_a_cover_count_far_below_the_other_two_is_a_typo(cover: float, expected: float) -> None:
    facts = _facts(
        (1, COVER, date(2024, 10, 18), OCTOBER, cover),
        (1, BALANCE, Q3, OCTOBER, 206e6),
        (1, WEIGHTED, Q3, OCTOBER, 209e6),
    )

    assert _counts(facts, {1: "0001002047"}, date(2024, 12, 31)) == {1: expected}


def test_a_split_changes_the_count_on_its_day_not_at_the_next_filing() -> None:
    split_day = date(2024, 9, 10)
    facts = _facts((1, COVER, Q2, AUGUST, 100.0), (1, COVER, Q3, OCTOBER, 1_010.0))
    ten_for_one = _splits((1, split_day, 10.0))
    ciks: dict[int, str | None] = {1: "0000000001"}

    assert _counts(facts, ciks, split_day, ten_for_one) == {1: 100.0}
    assert _counts(facts, ciks, date(2024, 9, 11), ten_for_one) == {1: 1_000.0}
    assert _counts(facts, ciks, date(2024, 10, 31), ten_for_one) == {1: 1_010.0}


def test_splits_compound_and_ones_before_the_first_filing_are_ignored() -> None:
    facts = _facts((1, COVER, Q2, AUGUST, 100.0))
    splits = _splits(
        (1, date(2020, 1, 2), 7.0), (1, date(2024, 9, 2), 2.0), (1, date(2024, 9, 9), 0.125)
    )

    assert _counts(facts, {1: "0000000001"}, date(2024, 12, 31), splits) == {1: 25.0}


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        pytest.param(3.000003, 300.0, id="three for one, as the vendor writes it"),
        pytest.param(1.5, 150.0, id="three for two"),
        pytest.param(0.005, 0.5, id="one for 200"),
        pytest.param(2.202, 100.0, id="HP spinning off HPE: the price fell, the count did not"),
        pytest.param(1.253, 100.0, id="GE spinning off Vernova"),
    ],
)
def test_a_spin_off_the_vendor_lists_as_a_split_does_not_change_the_count(
    ratio: float, expected: float
) -> None:
    facts = _facts((1, COVER, Q2, AUGUST, 100.0))
    splits = _splits((1, date(2024, 9, 10), ratio))

    assert _counts(facts, {1: "0000000001"}, date(2024, 12, 31), splits) == pytest.approx(
        {1: expected}, rel=1e-5
    )


def test_a_split_that_never_happened_scales_the_count_before_it() -> None:
    """Kinder Morgan did not split in January 2015, but the vendor says 10
    for 1 and multiplies every earlier raw price by 10. Counting a tenth of
    the shares until that day keeps count x price right."""
    phantom_day = date(2015, 1, 20)
    facts = _facts(
        (1, COVER, date(2014, 10, 24), date(2014, 10, 29), 1_028.0),
        (1, COVER, date(2015, 2, 2), date(2015, 2, 23), 2_130.0),
    )
    phantom = _splits((1, phantom_day, 10.0))
    kinder_morgan: dict[int, str | None] = {1: "0001506307"}

    assert _counts(facts, kinder_morgan, phantom_day, phantom) == pytest.approx({1: 102.8})
    assert _counts(facts, kinder_morgan, date(2015, 1, 21), phantom) == pytest.approx({1: 1_028.0})
    assert _counts(facts, kinder_morgan, date(2015, 3, 1), phantom) == pytest.approx({1: 2_130.0})


def test_a_database_without_the_new_sources_is_refused() -> None:
    """Otherwise every filing would look foreign and the universe would
    silently come out empty."""
    only_old_source = _facts((1, BALANCE, Q3, OCTOBER, 100.0))

    with pytest.raises(ValueError, match="ingest_edgar"):
        select_share_counts(only_old_source, _issuers({1: "0000000001"}), _splits())
