"""DB-backed tests for CA persistence + adjustment-event projection."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.ca_loader import (
    fetch_adjustment_events,
    persist_corporate_actions,
)
from equity_research.data.ingestion.eodhd.schema import Dividend, Split
from equity_research.data.storage.models import (
    CorporateAction,
    CorporateActionType,
    Security,
)

pytestmark = pytest.mark.integration


def _make_security(session: Session) -> Security:
    sec = Security(
        name="Test Issuer",
        asset_type="common_stock",
        primary_exchange="NASDAQ",
    )
    session.add(sec)
    session.flush()
    return sec


def _split(d: date, ratio: str) -> Split:
    return Split.from_wire({"date": d.isoformat(), "split": ratio})


def _div(d: date, amount: float) -> Dividend:
    return Dividend.model_validate(
        {
            "date": d.isoformat(),
            "declarationDate": "",
            "recordDate": "",
            "paymentDate": "",
            "period": "Quarterly",
            "value": amount,
            "unadjustedValue": amount,
            "currency": "USD",
        }
    )


def test_persist_inserts_splits_and_dividends(db_session: Session) -> None:
    sec = _make_security(db_session)
    splits = [_split(date(2020, 8, 31), "4.000000/1.000000")]
    divs = [_div(date(2020, 5, 8), 0.82), _div(date(2020, 8, 7), 0.82)]

    stats = persist_corporate_actions(
        db_session, security_id=sec.security_id, splits=splits, dividends=divs
    )
    db_session.flush()

    assert stats.splits_inserted == 1
    assert stats.dividends_inserted == 2
    rows = db_session.scalars(
        sa.select(CorporateAction).where(CorporateAction.security_id == sec.security_id)
    ).all()
    assert len(rows) == 3
    split_row = next(r for r in rows if r.action_type == CorporateActionType.stock_split.value)
    assert split_row.payload == {"ratio_to": 4.0, "ratio_from": 1.0}
    div_row = next(
        r
        for r in rows
        if r.action_type == CorporateActionType.cash_dividend.value
        and r.effective_date == date(2020, 5, 8)
    )
    assert div_row.payload["amount"] == 0.82
    assert div_row.payload["currency"] == "USD"


def test_persist_is_idempotent(db_session: Session) -> None:
    sec = _make_security(db_session)
    splits = [_split(date(2020, 8, 31), "4.000000/1.000000")]
    divs = [_div(date(2020, 5, 8), 0.82)]

    first = persist_corporate_actions(
        db_session, security_id=sec.security_id, splits=splits, dividends=divs
    )
    db_session.flush()
    second = persist_corporate_actions(
        db_session, security_id=sec.security_id, splits=splits, dividends=divs
    )
    db_session.flush()

    assert first.splits_inserted == 1
    assert first.dividends_inserted == 1
    assert second.splits_inserted == 0
    assert second.splits_skipped_existing == 1
    assert second.dividends_inserted == 0
    assert second.dividends_skipped_existing == 1


def test_persist_warns_on_payload_mismatch(db_session: Session) -> None:
    sec = _make_security(db_session)
    persist_corporate_actions(
        db_session,
        security_id=sec.security_id,
        splits=[],
        dividends=[_div(date(2020, 5, 8), 0.82)],
    )
    db_session.flush()

    # Same date, different amount.
    stats = persist_corporate_actions(
        db_session,
        security_id=sec.security_id,
        splits=[],
        dividends=[_div(date(2020, 5, 8), 0.85)],
    )
    db_session.flush()
    assert stats.payload_mismatch_warnings == 1
    # Existing row left as-is.
    row = db_session.scalar(
        sa.select(CorporateAction)
        .where(CorporateAction.security_id == sec.security_id)
        .where(CorporateAction.effective_date == date(2020, 5, 8))
    )
    assert row is not None
    assert row.payload["amount"] == 0.82


def test_fetch_adjustment_events_projects_typed_events(db_session: Session) -> None:
    sec = _make_security(db_session)
    persist_corporate_actions(
        db_session,
        security_id=sec.security_id,
        splits=[_split(date(2014, 6, 9), "7.000000/1.000000")],
        dividends=[_div(date(2020, 2, 7), 0.77)],
    )
    db_session.flush()

    events = fetch_adjustment_events(db_session, security_id=sec.security_id)
    assert len(events) == 2
    split_ev = next(e for e in events if e.action_type == "stock_split")
    assert split_ev.ratio_to == 7.0
    assert split_ev.ratio_from == 1.0
    div_ev = next(e for e in events if e.action_type == "cash_dividend")
    assert div_ev.amount == pytest.approx(0.77)


def test_persist_stores_unadjusted_amount(db_session: Session) -> None:
    """``payload.amount`` mirrors the EODHD ``unadjustedValue`` (as-paid)."""
    sec = _make_security(db_session)
    div = Dividend.model_validate(
        {
            "date": "2010-08-09",
            "declarationDate": "",
            "recordDate": "",
            "paymentDate": "",
            "period": "Quarterly",
            "value": 0.379,
            "unadjustedValue": 2.65,
            "currency": "USD",
        }
    )
    persist_corporate_actions(db_session, security_id=sec.security_id, splits=[], dividends=[div])
    db_session.flush()
    row = db_session.scalar(
        sa.select(CorporateAction).where(CorporateAction.security_id == sec.security_id)
    )
    assert row is not None
    assert row.payload["amount"] == pytest.approx(2.65)
    # Sanity: Decimal round-trip wasn't lossy.
    assert Decimal(str(row.payload["amount"])).is_finite()
