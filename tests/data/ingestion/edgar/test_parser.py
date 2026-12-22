"""Unit tests for the companyfacts/submissions parsers.

No I/O, no DB — these tests run in milliseconds against hand-built dicts.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from equity_research.data.ingestion.edgar.parser import (
    parse_company_facts,
    parse_submissions,
)

from .fixtures import companyfacts_payload, submissions_payload


def test_parse_submissions_extracts_basic_fields() -> None:
    parsed = parse_submissions(
        submissions_payload(
            cik=320193,
            name="Apple Inc.",
            tickers=("AAPL",),
            exchanges=("Nasdaq",),
        )
    )
    assert parsed.cik == 320193
    assert parsed.name == "Apple Inc."
    assert parsed.current_tickers == ("AAPL",)
    assert parsed.primary_exchange == "Nasdaq"


def test_parse_submissions_handles_missing_optional_fields() -> None:
    parsed = parse_submissions({"cik": 1, "name": "X", "tickers": [], "exchanges": []})
    assert parsed.current_tickers == ()
    assert parsed.primary_exchange is None


def test_parse_submissions_rejects_payload_without_cik() -> None:
    with pytest.raises(ValueError, match="missing 'cik'"):
        parse_submissions({"name": "x"})


def test_parse_company_facts_keeps_kept_forms_and_drops_others() -> None:
    facts = list(parse_company_facts(companyfacts_payload()))
    # Default fixture has 3 revenue obs (10-Q, 10-K/A, 8-K) and 1 assets obs.
    # The 8-K must be dropped → 2 revenue + 1 assets = 3.
    assert len(facts) == 3
    forms_seen = {(f.metric_name, f.filing_date) for f in facts}
    assert ("revenue", date(2023, 10, 30)) in forms_seen
    assert ("revenue", date(2024, 3, 15)) in forms_seen
    assert ("revenue", date(2023, 11, 15)) not in forms_seen  # the 8-K
    assert ("total_assets", date(2023, 10, 30)) in forms_seen


def test_parse_company_facts_emits_decimal_values() -> None:
    facts = list(parse_company_facts(companyfacts_payload()))
    revenues = [f for f in facts if f.metric_name == "revenue"]
    revenues_sorted = sorted(revenues, key=lambda f: f.filing_date)
    assert revenues_sorted[0].value == Decimal("100000")
    assert revenues_sorted[1].value == Decimal("99500")
    assert all(isinstance(f.value, Decimal) for f in facts)


def test_parse_company_facts_sets_period_start_only_for_duration_metrics() -> None:
    facts = list(parse_company_facts(companyfacts_payload()))
    revenue = next(f for f in facts if f.metric_name == "revenue")
    assets = next(f for f in facts if f.metric_name == "total_assets")
    assert revenue.period_start == date(2023, 7, 1)
    assert assets.period_start is None


def test_parse_company_facts_skips_unknown_concepts() -> None:
    payload = companyfacts_payload(
        extra_concepts={
            "TotallyMadeUpConcept": {
                "label": "x",
                "description": "y",
                "units": {"USD": [_obs(date(2023, 9, 30), date(2023, 10, 30), 1)]},
            }
        }
    )
    metric_names = {f.metric_name for f in parse_company_facts(payload)}
    assert "TotallyMadeUpConcept" not in metric_names
    assert "revenue" in metric_names


def test_parse_company_facts_skips_unit_mismatch() -> None:
    """Catalog declares Revenues unit = USD; payload that only has the concept
    under a non-USD unit must produce zero facts for revenue.
    """
    payload = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "label": "Revenues",
                    "description": "Total revenue.",
                    "units": {"EUR": [_obs(date(2023, 9, 30), date(2023, 10, 30), 100)]},
                }
            }
        }
    }
    assert list(parse_company_facts(payload)) == []


def test_parse_company_facts_drops_filings_before_period_end() -> None:
    """Defensive: filing_date < period_end would violate
    ``ck_fund_facts_filing_after_period`` so the parser must drop it."""
    payload = companyfacts_payload(
        revenue_observations=[
            {
                "start": "2023-07-01",
                "end": "2023-09-30",
                "val": 1,
                "accn": "0009999999-23-000010",
                "fy": 2023,
                "fp": "Q3",
                "form": "10-Q",
                "filed": "2023-09-01",  # Before period_end
            }
        ]
    )
    assert [f for f in parse_company_facts(payload) if f.metric_name == "revenue"] == []


def test_parse_company_facts_truncates_long_accession_numbers() -> None:
    long_accn = "X" * 50
    payload = companyfacts_payload(
        revenue_observations=[
            {
                "start": "2023-07-01",
                "end": "2023-09-30",
                "val": 1,
                "accn": long_accn,
                "fy": 2023,
                "fp": "Q3",
                "form": "10-Q",
                "filed": "2023-10-30",
            }
        ]
    )
    facts = [f for f in parse_company_facts(payload) if f.metric_name == "revenue"]
    assert facts[0].accession_number is not None
    assert len(facts[0].accession_number) == 20


def _obs(period_end: date, filed: date, val: float) -> dict[str, object]:
    start_month = period_end.month - 2 if period_end.month > 2 else 1
    return {
        "start": period_end.replace(month=start_month).isoformat(),
        "end": period_end.isoformat(),
        "val": val,
        "accn": "0001234567-23-000001",
        "fy": period_end.year,
        "fp": "Q3",
        "form": "10-Q",
        "filed": filed.isoformat(),
    }


def _share_obs(end: date, filed: date, val: int, *, form: str = "10-Q") -> dict[str, object]:
    return {**_obs(end, filed, val), "form": form}


def _share_payload(*, form: str) -> dict[str, object]:
    """One filing that states its share count in all three places."""
    end, filed = date(2024, 9, 30), date(2024, 10, 23)
    payload = companyfacts_payload(
        extra_concepts={
            "CommonStockSharesOutstanding": {
                "units": {"shares": [_share_obs(end, filed, 1_000, form=form)]}
            },
            "WeightedAverageNumberOfSharesOutstandingBasic": {
                "units": {
                    "shares": [
                        {**_share_obs(end, filed, 980, form=form), "start": "2024-07-01"},
                    ]
                }
            },
        }
    )
    payload["facts"]["dei"] = {
        "EntityCommonStockSharesOutstanding": {
            "units": {"shares": [_share_obs(date(2024, 10, 18), filed, 1_010, form=form)]}
        }
    }
    return payload


def _share_values(payload: dict[str, object]) -> dict[str, Decimal]:
    facts = parse_company_facts(payload)
    return {f.metric_name: f.value for f in facts if "shares" in f.metric_name}


def test_parse_company_facts_reads_every_place_a_filing_states_its_share_count() -> None:
    assert _share_values(_share_payload(form="10-Q")) == {
        "shares_outstanding_cover": Decimal(1_010),
        "shares_outstanding": Decimal(1_000),
        "weighted_shares_basic": Decimal(980),
    }


def test_foreign_annual_reports_do_not_add_new_share_counts() -> None:
    """A 20-F counts ordinary shares while the US price is per ADS, so
    the extra sources would misstate market cap by the ADS ratio."""
    assert _share_values(_share_payload(form="20-F")) == {"shares_outstanding": Decimal(1_000)}
