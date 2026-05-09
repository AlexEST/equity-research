"""Integration tests for :class:`EdgarLoader` against a real Postgres.

These tests:

* Use a `respx`-mocked :class:`EdgarClient` so we never hit SEC.
* Exercise the seeded ``metric_definitions`` rows (provided by the
  ``0002_seed_core_metrics`` migration), so the test DB also serves as a
  smoke check that the seed migration ran.
* Verify the bitemporal invariants the loader is responsible for: dedup
  on ``(security_id, metric_id, period_end, filing_date)``, restatement
  marking, additive ticker syncing.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
import respx
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.config import Settings
from equity_research.data.ingestion.edgar import (
    EdgarClient,
    EdgarLoader,
)
from equity_research.data.storage.models import (
    FundamentalsFact,
    MetricDefinition,
    Security,
    SecurityTicker,
)

from .fixtures import companyfacts_payload, submissions_payload

pytestmark = pytest.mark.integration

TEST_CIK = 9999999


@pytest.fixture
def edgar_settings(tmp_path: Path) -> Settings:
    return Settings(
        edgar_base_url="https://data.sec.gov",
        edgar_user_agent="Test Agent test@example.com",
        edgar_rate_limit_per_second=1000.0,
        edgar_cache_dir=tmp_path / "edgar_cache",
    )


def _route_company(mock: respx.MockRouter, cik: int) -> None:
    """Register both EDGAR routes for ``cik`` with default fixture payloads."""
    mock.get(f"/submissions/CIK{cik:010d}.json").mock(
        return_value=httpx.Response(
            200,
            json=submissions_payload(
                cik=cik, name="Test Issuer Inc.", tickers=("TST",), exchanges=("NASDAQ",)
            ),
        )
    )
    mock.get(f"/api/xbrl/companyfacts/CIK{cik:010d}.json").mock(
        return_value=httpx.Response(200, json=companyfacts_payload(cik=cik))
    )


def test_seed_migration_populated_metric_catalog(db_session: Session) -> None:
    """The ``0002_seed_core_metrics`` migration must populate the catalog
    before any loader test runs (otherwise the loader raises at startup)."""
    rows = db_session.scalars(sa.select(MetricDefinition)).all()
    names = {m.name for m in rows}
    assert {"revenue", "total_assets", "operating_cash_flow"}.issubset(names)


def test_ingest_creates_security_and_facts(db_session: Session, edgar_settings: Settings) -> None:
    with respx.mock(base_url=edgar_settings.edgar_base_url) as mock:
        _route_company(mock, TEST_CIK)
        with EdgarClient(edgar_settings) as client:
            loader = EdgarLoader(session=db_session, client=client)
            stats = loader.ingest_cik(TEST_CIK)

    # Default fixture: 2 revenue rows + 1 assets row = 3 facts (8-K dropped).
    assert stats.facts_seen == 3
    assert stats.facts_inserted == 3
    # One restatement: the second revenue filing for period_end 2023-09-30.
    assert stats.restatements_marked == 1
    assert stats.tickers_added == 1

    security = db_session.scalar(sa.select(Security).where(Security.cik == f"{TEST_CIK:010d}"))
    assert security is not None
    assert security.name == "Test Issuer Inc."
    assert security.primary_exchange == "NASDAQ"
    assert {t.ticker for t in security.tickers} == {"TST"}
    assert all(t.valid_to is None for t in security.tickers)
    # `valid_from` is the far-past sentinel so PIT lookups by ticker
    # don't silently miss for dates older than first ingestion.
    assert all(t.valid_from == date(1970, 1, 1) for t in security.tickers)


def test_ingest_marks_restatement_correctly(db_session: Session, edgar_settings: Settings) -> None:
    with respx.mock(base_url=edgar_settings.edgar_base_url) as mock:
        _route_company(mock, TEST_CIK)
        with EdgarClient(edgar_settings) as client:
            loader = EdgarLoader(session=db_session, client=client)
            loader.ingest_cik(TEST_CIK)

    revenue_metric = db_session.scalar(
        sa.select(MetricDefinition).where(MetricDefinition.name == "revenue")
    )
    assert revenue_metric is not None

    facts = db_session.scalars(
        sa.select(FundamentalsFact)
        .where(FundamentalsFact.metric_id == revenue_metric.metric_id)
        .order_by(FundamentalsFact.filing_date)
    ).all()
    assert len(facts) == 2
    assert facts[0].is_restatement is False
    assert facts[1].is_restatement is True
    assert facts[0].value == Decimal("100000")
    assert facts[1].value == Decimal("99500")


def test_ingest_is_idempotent_on_repeat(db_session: Session, edgar_settings: Settings) -> None:
    """Re-ingesting the same CIK with the same payload must insert zero new
    facts (every row is already present at the bitemporal key)."""
    with respx.mock(base_url=edgar_settings.edgar_base_url) as mock:
        _route_company(mock, TEST_CIK)
        with EdgarClient(edgar_settings) as client:
            loader = EdgarLoader(session=db_session, client=client)
            first = loader.ingest_cik(TEST_CIK)
            second = loader.ingest_cik(TEST_CIK)

    assert first.facts_inserted == 3
    assert second.facts_inserted == 0
    assert second.tickers_added == 0


def test_ingest_does_not_close_existing_tickers(
    db_session: Session, edgar_settings: Settings
) -> None:
    """The loader is additive: a ticker that already exists must keep its
    open ``valid_to = NULL`` and not be duplicated."""
    with respx.mock(base_url=edgar_settings.edgar_base_url) as mock:
        _route_company(mock, TEST_CIK)
        with EdgarClient(edgar_settings) as client:
            loader = EdgarLoader(session=db_session, client=client)
            loader.ingest_cik(TEST_CIK)
            loader.ingest_cik(TEST_CIK)  # second pass

    tickers = db_session.scalars(
        sa.select(SecurityTicker).where(
            SecurityTicker.security_id
            == db_session.scalar(
                sa.select(Security.security_id).where(Security.cik == f"{TEST_CIK:010d}")
            )
        )
    ).all()
    assert len(tickers) == 1
    assert tickers[0].ticker == "TST"
    assert tickers[0].valid_to is None


def test_ingest_closes_orphaned_ticker_on_rebrand(
    db_session: Session, edgar_settings: Settings
) -> None:
    """Re-ingesting a CIK whose submissions payload now reports a different
    ticker (the FB→META class of events on the same CIK) must close the
    orphaned interval and open a fresh one for the new code. Without this
    the EXCLUDE GIST constraint on overlapping intervals rejects the
    second insert and the whole batch fails."""
    with respx.mock(base_url=edgar_settings.edgar_base_url) as mock:
        mock.get(f"/submissions/CIK{TEST_CIK:010d}.json").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json=submissions_payload(
                        cik=TEST_CIK, tickers=("TST",), exchanges=("NASDAQ",)
                    ),
                ),
                httpx.Response(
                    200,
                    json=submissions_payload(
                        cik=TEST_CIK, tickers=("TST_NEW",), exchanges=("NASDAQ",)
                    ),
                ),
            ]
        )
        mock.get(f"/api/xbrl/companyfacts/CIK{TEST_CIK:010d}.json").mock(
            return_value=httpx.Response(200, json=companyfacts_payload(cik=TEST_CIK))
        )
        with EdgarClient(edgar_settings) as client:
            loader = EdgarLoader(session=db_session, client=client)
            loader.ingest_cik(TEST_CIK)
            second = loader.ingest_cik(TEST_CIK, force_refresh=True)

    assert second.tickers_added == 1

    security_id = db_session.scalar(
        sa.select(Security.security_id).where(Security.cik == f"{TEST_CIK:010d}")
    )
    assert security_id is not None
    rows = db_session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == security_id)
        .order_by(SecurityTicker.ticker)
    ).all()
    by_ticker = {t.ticker: t for t in rows}
    assert set(by_ticker) == {"TST", "TST_NEW"}
    # Adjacent intervals: TST closes at today, TST_NEW opens at today.
    assert by_ticker["TST"].valid_from == date(1970, 1, 1)
    assert by_ticker["TST"].valid_to == date.today()
    assert by_ticker["TST_NEW"].valid_from == date.today()
    assert by_ticker["TST_NEW"].valid_to is None


def test_pit_query_recovers_as_reported_value(
    db_session: Session, edgar_settings: Settings
) -> None:
    """Spot-check the bitemporal query that the access layer will rely on:
    "what was revenue for period 2023-09-30, as known on 2023-12-01?"."""
    with respx.mock(base_url=edgar_settings.edgar_base_url) as mock:
        _route_company(mock, TEST_CIK)
        with EdgarClient(edgar_settings) as client:
            EdgarLoader(session=db_session, client=client).ingest_cik(TEST_CIK)

    revenue_metric_id = db_session.scalar(
        sa.select(MetricDefinition.metric_id).where(MetricDefinition.name == "revenue")
    )
    security_id = db_session.scalar(
        sa.select(Security.security_id).where(Security.cik == f"{TEST_CIK:010d}")
    )
    assert revenue_metric_id is not None
    assert security_id is not None

    as_of_pre_restatement = db_session.scalar(
        sa.select(FundamentalsFact.value)
        .where(FundamentalsFact.security_id == security_id)
        .where(FundamentalsFact.metric_id == revenue_metric_id)
        .where(FundamentalsFact.period_end == date(2023, 9, 30))
        .where(FundamentalsFact.filing_date <= date(2023, 12, 1))
        .order_by(FundamentalsFact.filing_date.desc())
        .limit(1)
    )
    as_of_post_restatement = db_session.scalar(
        sa.select(FundamentalsFact.value)
        .where(FundamentalsFact.security_id == security_id)
        .where(FundamentalsFact.metric_id == revenue_metric_id)
        .where(FundamentalsFact.period_end == date(2023, 9, 30))
        .where(FundamentalsFact.filing_date <= date(2024, 6, 1))
        .order_by(FundamentalsFact.filing_date.desc())
        .limit(1)
    )

    assert as_of_pre_restatement == Decimal("100000")  # original 10-Q
    assert as_of_post_restatement == Decimal("99500")  # restated 10-K/A
