"""Persist parsed EDGAR records into the bitemporal data store.

Public entry point is :class:`EdgarLoader`. Each :meth:`EdgarLoader.ingest_cik`
call:

1. Fetches submissions + companyfacts via :class:`EdgarClient`
2. Upserts ``securities`` row keyed by CIK; sets ``name`` and
   ``primary_exchange`` from the submissions payload.
3. Ensures a ``security_tickers`` row exists for every current ticker
   (open-ended ``valid_to = NULL``). We don't *delete* old ticker rows —
   tickers we no longer see may have been retired but are still part of
   the historical record.
4. Bulk-inserts every parsed :class:`ParsedFact` into ``fundamentals_facts``,
   skipping rows that already exist for the same
   ``(security_id, metric_id, period_end, filing_date)`` (the bitemporal key).

Restatement marking
-------------------

A ``fundamentals_facts`` row is a restatement iff there is an *earlier*
``filing_date`` for the same ``(security_id, metric_id, period_end)``.
After every batch insert we run a single SQL update against the rows we
just wrote, setting ``is_restatement = TRUE`` where the bitemporal chain
has more than one element. Computing it as a derived column keeps the
flag consistent with the bitemporal invariant; storing it lets fast
"give me restatements only" queries skip the self-join.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import sqlalchemy as sa
from sqlalchemy import CursorResult
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from equity_research.data.storage.models import (
    AssetType,
    FundamentalsFact,
    MetricDefinition,
    Security,
    SecurityTicker,
)
from equity_research.logging import get_logger

from .client import EdgarClient
from .parser import ParsedFact, ParsedSubmission, parse_company_facts, parse_submissions

_log = get_logger(__name__)

# Sentinel for newly-opened ticker intervals when the loader has no
# evidence of when the ticker actually started trading. EDGAR submissions
# only expose the *current* set of tickers; refining this to the real
# first-trading-date is the prices loader's job (step 4b).
_TICKER_VALID_FROM_SENTINEL = date(1970, 1, 1)
_ONE_DAY = timedelta(days=1)


@dataclass(slots=True)
class IngestionStats:
    """Per-CIK summary returned by :meth:`EdgarLoader.ingest_cik`."""

    cik: int
    security_id: int
    facts_seen: int = 0
    facts_inserted: int = 0
    restatements_marked: int = 0
    tickers_added: int = 0


class EdgarLoader:
    """Bind together the HTTP client, parser, and DB session.

    The loader owns a :class:`Session` for the duration of one ingestion
    run; callers manage the surrounding transaction (commit / rollback).
    The default policy is "all-or-nothing per CIK": each
    :meth:`ingest_cik` call flushes but does not commit, so the caller
    can wrap multiple CIKs in one transaction or split them.
    """

    # Insert facts in chunks rather than one-shot to keep memory predictable
    # for large issuers (Apple's catalog-filtered fact stream is ~30k rows).
    INSERT_CHUNK = 1000

    def __init__(self, session: Session, client: EdgarClient) -> None:
        self._session = session
        self._client = client
        # Cache the catalog (~15 rows) for the loader's lifetime.
        self._metric_id_by_name: dict[str, int] = self._load_metric_catalog()

    # ----- public API -----

    def ingest_cik(self, cik: int, *, force_refresh: bool = False) -> IngestionStats:
        """Fetch, parse, and persist one CIK. Flushes; does not commit."""
        submissions_payload = self._client.fetch_submissions(cik, force_refresh=force_refresh)
        facts_payload = self._client.fetch_company_facts(cik, force_refresh=force_refresh)

        submission = parse_submissions(submissions_payload)
        if submission.cik != cik:
            # Defensive: we identify on CIK; if the payload disagrees, the
            # cache is mis-keyed and downstream FKs would be wrong.
            raise ValueError(
                f"submissions CIK mismatch: requested {cik}, payload says {submission.cik}"
            )

        security = self._upsert_security(submission)
        tickers_added = self._sync_current_tickers(security, submission)
        facts = list(parse_company_facts(facts_payload))

        stats = IngestionStats(
            cik=cik,
            security_id=security.security_id,
            facts_seen=len(facts),
            tickers_added=tickers_added,
        )
        if facts:
            stats.facts_inserted = self._insert_facts(security.security_id, facts)
            stats.restatements_marked = self._mark_restatements(security.security_id)

        _log.info(
            "edgar.ingest.done",
            cik=cik,
            security_id=security.security_id,
            facts_seen=stats.facts_seen,
            facts_inserted=stats.facts_inserted,
            restatements_marked=stats.restatements_marked,
            tickers_added=stats.tickers_added,
        )
        return stats

    # ----- internals -----

    def _load_metric_catalog(self) -> dict[str, int]:
        rows = self._session.execute(
            sa.select(MetricDefinition.name, MetricDefinition.metric_id)
        ).all()
        if not rows:
            raise RuntimeError(
                "metric_definitions is empty — run `alembic upgrade head` "
                "to apply the seed migration before ingesting."
            )
        return {name: metric_id for name, metric_id in rows}

    def _upsert_security(self, sub: ParsedSubmission) -> Security:
        cik_str = f"{sub.cik:010d}"
        existing = self._session.scalar(sa.select(Security).where(Security.cik == cik_str))
        if existing is not None:
            # Refresh the human-readable fields. ``updated_at`` is left to a
            # future ``onupdate=`` change on the model — not adding it here
            # because the schema migration already shipped without it.
            existing.name = sub.name
            if sub.primary_exchange and not existing.primary_exchange:
                existing.primary_exchange = sub.primary_exchange
            self._session.flush()
            return existing

        security = Security(
            cik=cik_str,
            name=sub.name,
            asset_type=AssetType.common_stock.value,
            primary_exchange=sub.primary_exchange,
        )
        self._session.add(security)
        self._session.flush()
        return security

    def _sync_current_tickers(self, security: Security, sub: ParsedSubmission) -> int:
        """Reconcile the open ticker-history rows with the current set.

        EDGAR's submissions endpoint only exposes the *current* set of
        tickers. On a rebrand (e.g. FB→META on the same CIK) the incoming
        list contains a code we have not seen, and the previously-open
        row carries a code that is no longer present. The non-overlap
        GIST constraint on ``(security_id, [valid_from, valid_to))`` would
        reject inserting a second open-ended row for the same security,
        so we close the orphaned open intervals first, then add the new
        ones. All updates happen inside a single ``begin_nested`` so a
        partial failure rolls back to the pre-call state.

        Multi-ticker CIKs: EDGAR can publish multiple "current" tickers
        for one CIK when the issuer has warrants, preferred series, or
        multi-class shares (e.g. RUM + RUMBW, MOG-A + MOG-B). Each of
        those tickers maps to a **different** ``Security`` row in our
        schema (one ``security_id`` per share class). The loader binds
        to one Security per CIK (the first match in :meth:`_upsert_security`),
        so attaching every EDGAR-current ticker as a new open-ended row
        for that one ``security_id`` is a category error — and would
        trip the GIST constraint anyway. If an existing row already
        keeps an open interval for one of the incoming tickers (the
        canonical case for an EODHD-loaded security), we skip the
        ``new_codes`` insertion. EODHD remains the source of truth for
        per-class tickers; EDGAR only enriches the facts.
        """
        if not sub.current_tickers:
            return 0

        incoming = set(sub.current_tickers)
        existing_rows = self._session.scalars(
            sa.select(SecurityTicker).where(SecurityTicker.security_id == security.security_id)
        ).all()
        existing_codes = {t.ticker for t in existing_rows}
        orphans = [t for t in existing_rows if t.valid_to is None and t.ticker not in incoming]
        new_codes = [t for t in sub.current_tickers if t not in existing_codes]
        # Drop ``new_codes`` when an existing open-ended row for an
        # incoming ticker is going to stay open — only a rebrand
        # (orphan present) or a fresh empty security warrants opening
        # a new interval.
        has_kept_open = any(
            t.valid_to is None and t.ticker in incoming for t in existing_rows
        )
        if has_kept_open and new_codes:
            _log.info(
                "edgar.ingest.skip_extra_tickers",
                cik=sub.cik,
                security_id=security.security_id,
                kept=[t.ticker for t in existing_rows if t.valid_to is None],
                extra=new_codes,
            )
            new_codes = []
        if not orphans and not new_codes:
            return 0

        today = date.today()
        # Sentinel is safe only when this is the first ticker the loader
        # has ever opened for this security; otherwise the new interval
        # would overlap one of the existing rows on the (security_id,
        # daterange) GIST constraint. On a rebrand we use ``today`` —
        # the only timestamp we actually have for the visibility cutover.
        new_valid_from = _TICKER_VALID_FROM_SENTINEL if not existing_rows else today
        with self._session.begin_nested():
            for orphan in orphans:
                # CHECK ``valid_to > valid_from`` is satisfied even if the
                # row was just inserted today (e.g. legacy data with
                # valid_from=today): close at least one day past the start.
                orphan.valid_to = max(today, orphan.valid_from + _ONE_DAY)
            for ticker in new_codes:
                self._session.add(
                    SecurityTicker(
                        security_id=security.security_id,
                        ticker=ticker,
                        valid_from=new_valid_from,
                        valid_to=None,
                    )
                )
            self._session.flush()
        return len(new_codes)

    def _insert_facts(self, security_id: int, facts: Sequence[ParsedFact]) -> int:
        """Bulk-insert facts, skipping duplicates of the bitemporal key."""
        rows: list[dict[str, object]] = []
        unknown: set[str] = set()
        for f in facts:
            metric_id = self._metric_id_by_name.get(f.metric_name)
            if metric_id is None:
                unknown.add(f.metric_name)
                continue
            rows.append(
                {
                    "security_id": security_id,
                    "metric_id": metric_id,
                    "period_end": f.period_end,
                    "period_start": f.period_start,
                    "fiscal_period": f.fiscal_period,
                    "filing_date": f.filing_date,
                    "accession_number": f.accession_number,
                    "value": f.value,
                    # `is_restatement` is corrected after the batch insert.
                    "is_restatement": False,
                }
            )

        if unknown:
            # Catalog drift — should never trip given parser+catalog share
            # the same source of truth. Surface loudly.
            _log.warning(
                "edgar.loader.unknown_metric",
                security_id=security_id,
                unknown=sorted(unknown),
            )

        inserted = 0
        for chunk in _chunked(rows, self.INSERT_CHUNK):
            stmt = (
                pg_insert(FundamentalsFact)
                .values(chunk)
                .on_conflict_do_nothing(constraint="uq_fund_facts_pit_key")
                .returning(FundamentalsFact.fact_id)
            )
            result = self._session.execute(stmt)
            inserted += len(result.scalars().all())
        return inserted

    def _mark_restatements(self, security_id: int) -> int:
        """Set ``is_restatement = TRUE`` on rows that aren't the earliest
        filing for their ``(security_id, metric_id, period_end)`` triple.

        Run after every batch insert so the flag stays consistent with
        the bitemporal chain. Only this CIK's rows are touched.
        """
        # MIN(filing_date) per chain → original. Anything above is a restatement.
        update = sa.text(
            """
            UPDATE fundamentals_facts AS f
               SET is_restatement = TRUE
              FROM (
                  SELECT security_id, metric_id, period_end,
                         MIN(filing_date) AS first_filing
                    FROM fundamentals_facts
                   WHERE security_id = :security_id
                   GROUP BY security_id, metric_id, period_end
              ) AS chain
             WHERE f.security_id = chain.security_id
               AND f.metric_id    = chain.metric_id
               AND f.period_end   = chain.period_end
               AND f.filing_date  > chain.first_filing
               AND f.is_restatement = FALSE
            """
        )
        result = self._session.execute(update, {"security_id": security_id})
        # ``Session.execute`` is typed as returning ``Result``; for an UPDATE
        # the runtime object is a ``CursorResult`` exposing ``rowcount``.
        assert isinstance(result, CursorResult)
        return int(result.rowcount or 0)


def _chunked(seq: Sequence[dict[str, object]], size: int) -> Iterable[list[dict[str, object]]]:
    if size <= 0:
        raise ValueError(f"chunk size must be positive, got {size}")
    for start in range(0, len(seq), size):
        yield list(seq[start : start + size])
