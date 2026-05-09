"""Persist EODHD splits and dividends into ``corporate_actions``.

EODHD ships two relevant endpoints:

* ``/splits/{TICKER}.{EX}`` → ``stock_split`` rows. Payload mirrors the
  CRSP shape ``{ratio_to, ratio_from}`` (e.g. a 4-for-1 has
  ``ratio_to=4``, ``ratio_from=1``).
* ``/div/{TICKER}.{EX}`` → ``cash_dividend`` rows. Payload carries the
  unadjusted amount (the as-paid USD/share value), currency, period,
  and the announcement / record / payment dates if EODHD has them.

Both feed the bitemporal ``corporate_actions`` table:

* ``effective_date`` = ex-date (the EODHD ``date`` field).
* ``knowable_date`` = ``declaration_date`` for dividends if available,
  otherwise the ex-date. EODHD doesn't ship an announcement date for
  splits, so we fall back to the ex-date there as well.
* ``source = "eodhd"``.

Idempotency is enforced in code via a lookup on
``(security_id, action_type, effective_date, source)`` — there is no DB
unique constraint because the schema (step 2) intentionally allows
multiple sources to record the same effective_date independently.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.adjustments import CorporateActionEvent
from equity_research.data.ingestion.eodhd.schema import Dividend, Split
from equity_research.data.storage.models import CorporateAction, CorporateActionType
from equity_research.logging import get_logger

_log = get_logger(__name__)
_SOURCE = "eodhd"


@dataclass
class CaLoadStats:
    splits_inserted: int = 0
    splits_skipped_existing: int = 0
    dividends_inserted: int = 0
    dividends_skipped_existing: int = 0
    payload_mismatch_warnings: int = 0


def persist_corporate_actions(
    session: Session,
    *,
    security_id: int,
    splits: list[Split],
    dividends: list[Dividend],
) -> CaLoadStats:
    """Upsert splits + dividends for one security. Returns counters.

    Re-running with the same input is a no-op aside from the
    ``skipped_existing`` counters; the caller does not need to dedupe
    upstream.
    """
    stats = CaLoadStats()

    existing_keys = _existing_ca_keys(session, security_id)

    for split in splits:
        key = (CorporateActionType.stock_split.value, split.date)
        split_payload: dict[str, object] = {
            "ratio_to": float(split.ratio_to),
            "ratio_from": float(split.ratio_from),
        }
        if key in existing_keys:
            _check_payload_match(
                session,
                security_id,
                key,
                split_payload,
                stats,
            )
            stats.splits_skipped_existing += 1
            continue
        session.add(
            CorporateAction(
                security_id=security_id,
                action_type=CorporateActionType.stock_split.value,
                effective_date=split.date,
                knowable_date=split.date,
                payload=split_payload,
                source=_SOURCE,
            )
        )
        stats.splits_inserted += 1

    for div in dividends:
        key = (CorporateActionType.cash_dividend.value, div.date)
        payload: dict[str, object] = {
            "amount": float(div.unadjusted_value),
            "currency": div.currency,
            "period": div.period,
            "declaration_date": _iso(div.declaration_date),
            "record_date": _iso(div.record_date),
            "payment_date": _iso(div.payment_date),
        }
        # EODHD ships some special / late dividends with
        # declarationDate AFTER the ex-date (the schema CHECK
        # forbids knowable > effective). Clamp to ex-date in that
        # case so the row still loads; the original declaration
        # date is preserved in the payload for audit.
        knowable = (
            div.declaration_date
            if div.declaration_date is not None and div.declaration_date <= div.date
            else div.date
        )
        if key in existing_keys:
            _check_payload_match(
                session,
                security_id,
                key,
                payload,
                stats,
            )
            stats.dividends_skipped_existing += 1
            continue
        session.add(
            CorporateAction(
                security_id=security_id,
                action_type=CorporateActionType.cash_dividend.value,
                effective_date=div.date,
                knowable_date=knowable,
                payload=payload,
                source=_SOURCE,
            )
        )
        stats.dividends_inserted += 1

    return stats


def fetch_adjustment_events(
    session: Session,
    *,
    security_id: int,
) -> list[CorporateActionEvent]:
    """Read every CA for this security and project to adjustment events.

    Reads all sources, not just ``eodhd``: if a future ingest path
    (manual entry, alternate vendor) inserts a stock_split, we still
    want the adjusted close to honour it.
    """
    rows = session.scalars(
        sa.select(CorporateAction)
        .where(CorporateAction.security_id == security_id)
        .where(
            CorporateAction.action_type.in_(
                [
                    CorporateActionType.stock_split.value,
                    CorporateActionType.cash_dividend.value,
                ]
            )
        )
        .order_by(CorporateAction.effective_date)
    ).all()

    events: list[CorporateActionEvent] = []
    for row in rows:
        if row.action_type == CorporateActionType.stock_split.value:
            events.append(
                CorporateActionEvent(
                    effective_date=row.effective_date,
                    action_type="stock_split",
                    ratio_to=float(row.payload["ratio_to"]),
                    ratio_from=float(row.payload["ratio_from"]),
                )
            )
        elif row.action_type == CorporateActionType.cash_dividend.value:
            events.append(
                CorporateActionEvent(
                    effective_date=row.effective_date,
                    action_type="cash_dividend",
                    amount=float(row.payload["amount"]),
                )
            )
    return events


# ----- internals -----


def _existing_ca_keys(session: Session, security_id: int) -> set[tuple[str, date]]:
    rows = session.execute(
        sa.select(CorporateAction.action_type, CorporateAction.effective_date)
        .where(CorporateAction.security_id == security_id)
        .where(CorporateAction.source == _SOURCE)
    ).all()
    return {(at, ed) for at, ed in rows}


def _check_payload_match(
    session: Session,
    security_id: int,
    key: tuple[str, date],
    new_payload: Mapping[str, object],
    stats: CaLoadStats,
) -> None:
    """Log a warning if EODHD shipped a different payload for an existing CA.

    The row is left as-is; the caller can audit by reading the latest
    row and comparing. Vendor backfills sometimes correct old amounts
    (a missed stock dividend etc.) and overwriting silently would hide
    that.
    """
    action_type, effective_date = key
    existing = session.scalar(
        sa.select(CorporateAction.payload)
        .where(CorporateAction.security_id == security_id)
        .where(CorporateAction.action_type == action_type)
        .where(CorporateAction.effective_date == effective_date)
        .where(CorporateAction.source == _SOURCE)
    )
    if existing != new_payload:
        stats.payload_mismatch_warnings += 1
        _log.warning(
            "eodhd.ca.payload_mismatch",
            security_id=security_id,
            action_type=action_type,
            effective_date=str(effective_date),
            existing=existing,
            incoming=new_payload,
        )


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d is not None else None


__all__ = ["CaLoadStats", "fetch_adjustment_events", "persist_corporate_actions"]
