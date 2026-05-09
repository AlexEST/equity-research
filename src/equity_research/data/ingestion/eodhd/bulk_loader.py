"""Daily bulk-update orchestrator (step 4c).

One ``GET /eod-bulk-last-day/{EXCHANGE_GROUP}`` call returns the
latest-day bars for every security on the exchange (~50k rows for US).
We filter to securities with an active ``SecurityTicker``, append each
matched row to the year-partitioned parquet, and trigger a per-ticker
re-pull for any security whose corporate-action history has an entry
in the gap between the previously persisted bar and the bulk day.

Why re-pull instead of an adj/close ratio drift check?

* On a real split day, vendor ``adjusted_close`` ≈ ``close`` for both
  the previously persisted row (no future events at the time of write)
  and the bulk row, so a ratio-based check has a false negative on the
  exact event it was meant to catch.
* The vendor *retroactively* re-adjusts older bars after a split. The
  parquet stays out of sync with the vendor's authoritative adjustment
  series until we re-fetch ``/eod`` per ticker. Forcing a re-pull
  whenever a CA falls in the gap is the simplest way to keep persisted
  history aligned.

Cost is bounded: only securities with a known CA in the gap re-pull,
which for US is on the order of "splits + dividends per day across the
universe". A CSV record of every triggered re-pull is written to the
report directory for operator audit.

What this module does **not** do:

* It does not insert securities. The bulk endpoint may return rows
  whose ``code`` is not in our ``security_tickers`` (delisted,
  filtered out by the universe scope, etc.); those are silently
  skipped and counted in ``rows_skipped_no_ticker``.
* It does not detect *unrecorded* retroactive vendor re-adjustments
  (the vendor re-adjusts old bars but no new CA is shipped). That is
  out of scope for the MVP.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.client import EodhdClient
from equity_research.data.ingestion.eodhd.parser import parse_bulk_bars
from equity_research.data.ingestion.eodhd.prices_loader import ingest_prices_for_ticker
from equity_research.data.ingestion.eodhd.schema import BulkBar
from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage
from equity_research.data.ingestion.eodhd.universe import ALLOWED_EXCHANGES
from equity_research.data.storage.models import (
    CorporateAction,
    CorporateActionType,
    Security,
    SecurityTicker,
)
from equity_research.logging import get_logger

_log = get_logger(__name__)

_REPULL_TRIGGERING_ACTIONS: tuple[str, ...] = (
    CorporateActionType.stock_split.value,
    CorporateActionType.cash_dividend.value,
)


@dataclass(frozen=True, slots=True)
class RepullEvent:
    security_id: int
    ticker: str
    bar_date: date
    ca_action_type: str
    ca_effective_date: date
    bars_after_repull: int


@dataclass
class BulkLoadStats:
    fetched_rows: int = 0
    matched_rows: int = 0
    rows_skipped_no_ticker: int = 0
    securities_updated: int = 0
    repull_events: list[RepullEvent] = field(default_factory=list)


def ingest_bulk_day(
    session: Session,
    *,
    client: EodhdClient,
    storage: PricesStorage,
    exchange_group: str = "US",
    bulk_date: date | None = None,
    report_dir: Path | None = None,
    force_refresh: bool = False,
) -> BulkLoadStats:
    """Pull bulk last-day, append matched rows to parquet, and re-pull
    per-ticker history for any security with a corporate action in the
    gap between the previously persisted bar and the bulk bar.

    ``bulk_date`` lets the caller pin a specific session (for backfill
    of a missed day); default is whatever EODHD considers "latest".
    """
    raw = client.fetch_bulk_last_day(
        exchange_group,
        date=bulk_date.isoformat() if bulk_date is not None else None,
        force_refresh=force_refresh,
    )
    bars = parse_bulk_bars(raw)
    stats = BulkLoadStats(fetched_rows=len(bars))

    active_map = _load_active_ticker_map(session)
    matched: list[tuple[int, BulkBar]] = []
    for bar in bars:
        security_id = active_map.get(bar.code)
        if security_id is None:
            stats.rows_skipped_no_ticker += 1
            continue
        matched.append((security_id, bar))
    stats.matched_rows = len(matched)

    _log.info(
        "eodhd.bulk.fetched",
        exchange_group=exchange_group,
        bulk_date=str(bulk_date) if bulk_date else "latest",
        fetched=stats.fetched_rows,
        matched=stats.matched_rows,
        skipped_no_ticker=stats.rows_skipped_no_ticker,
    )

    # Identify candidates BEFORE upsert: the upsert overwrites the
    # date row in parquet, but we need the *previously* persisted bar's
    # date to bound the CA window.
    candidates = _select_repull_candidates(
        session=session,
        storage=storage,
        matched=matched,
    )

    by_security: dict[int, list[BulkBar]] = {}
    for security_id, bar in matched:
        by_security.setdefault(security_id, []).append(bar)

    for security_id, security_bars in by_security.items():
        frame = _bars_to_frame(security_id=security_id, bars=security_bars)
        if not frame.is_empty():
            storage.upsert_security(security_id=security_id, frame=frame)
            stats.securities_updated += 1

    for security_id, bar, ca in candidates:
        primary_exchange = session.scalar(
            sa.select(Security.primary_exchange).where(Security.security_id == security_id)
        )
        if primary_exchange is None:
            continue
        repull_stats = ingest_prices_for_ticker(
            session,
            client=client,
            storage=storage,
            ticker=bar.code,
            exchange_group=exchange_group,
            primary_exchange=primary_exchange,
            force_refresh=True,
        )
        stats.repull_events.append(
            RepullEvent(
                security_id=security_id,
                ticker=bar.code,
                bar_date=bar.date,
                ca_action_type=ca.action_type,
                ca_effective_date=ca.effective_date,
                bars_after_repull=repull_stats.bars,
            )
        )

    if report_dir is not None and stats.repull_events:
        _write_repull_report(stats.repull_events, dir_path=report_dir, bulk_date=bulk_date)

    if stats.repull_events:
        _log.info(
            "eodhd.bulk.repull_triggered",
            count=len(stats.repull_events),
            sample=[
                {
                    "ticker": e.ticker,
                    "ca": e.ca_action_type,
                    "eff_date": e.ca_effective_date.isoformat(),
                }
                for e in stats.repull_events[:5]
            ],
        )

    return stats


# ----- internals -----


def _load_active_ticker_map(session: Session) -> Mapping[str, int]:
    """Return {ticker: security_id} for securities on allowed exchanges
    with an open SecurityTicker interval (``valid_to IS NULL``).

    The map is bounded by the universe filter (NYSE / NASDAQ / AMEX)
    so the bulk loader does not accidentally write rows for ETFs or
    PINK issuers that 4a deliberately excluded.
    """
    rows = session.execute(
        sa.select(SecurityTicker.ticker, SecurityTicker.security_id)
        .join(Security, SecurityTicker.security_id == Security.security_id)
        .where(SecurityTicker.valid_to.is_(None))
        .where(Security.primary_exchange.in_(sorted(ALLOWED_EXCHANGES)))
    ).all()
    return {ticker: security_id for ticker, security_id in rows}


def _bars_to_frame(*, security_id: int, bars: list[BulkBar]) -> pl.DataFrame:
    if not bars:
        return pl.DataFrame(schema=PRICES_SCHEMA)
    return pl.DataFrame(
        {
            "security_id": [security_id] * len(bars),
            "ticker": [b.code for b in bars],
            "date": [b.date for b in bars],
            "open": [float(b.open) for b in bars],
            "high": [float(b.high) for b in bars],
            "low": [float(b.low) for b in bars],
            "close": [float(b.close) for b in bars],
            "volume": [b.volume for b in bars],
            "adjusted_close": [float(b.adjusted_close) for b in bars],
        },
        schema=PRICES_SCHEMA,
    )


def _select_repull_candidates(
    *,
    session: Session,
    storage: PricesStorage,
    matched: list[tuple[int, BulkBar]],
) -> list[tuple[int, BulkBar, CorporateAction]]:
    """Flag securities whose CA history overlaps the gap between the
    previously persisted bar and the bulk bar.

    Pre-existing CAs older than the previously persisted bar are not
    grounds for a re-pull — at the time the parquet was last refreshed
    they were already accounted for.
    """
    candidates: list[tuple[int, BulkBar, CorporateAction]] = []
    for security_id, bar in matched:
        history = storage.read_security(security_id)
        before_today = history.filter(pl.col("date") < bar.date)
        if before_today.height == 0:
            continue
        prev_date_value = before_today["date"].max()
        if not isinstance(prev_date_value, date):
            continue
        ca = _find_triggering_ca(
            session,
            security_id=security_id,
            after=prev_date_value,
            up_to=bar.date,
        )
        if ca is not None:
            candidates.append((security_id, bar, ca))
    return candidates


def _find_triggering_ca(
    session: Session,
    *,
    security_id: int,
    after: date,
    up_to: date,
) -> CorporateAction | None:
    return session.scalars(
        sa.select(CorporateAction)
        .where(CorporateAction.security_id == security_id)
        .where(CorporateAction.effective_date > after)
        .where(CorporateAction.effective_date <= up_to)
        .where(CorporateAction.action_type.in_(_REPULL_TRIGGERING_ACTIONS))
        .order_by(CorporateAction.effective_date.desc())
        .limit(1)
    ).first()


def _write_repull_report(
    events: list[RepullEvent],
    *,
    dir_path: Path,
    bulk_date: date | None,
) -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    stamp = (bulk_date or events[0].bar_date).isoformat()
    report_path = dir_path / f"repull_{stamp}.csv"
    rows = [
        {
            "security_id": e.security_id,
            "ticker": e.ticker,
            "bar_date": e.bar_date.isoformat(),
            "ca_action_type": e.ca_action_type,
            "ca_effective_date": e.ca_effective_date.isoformat(),
            "bars_after_repull": e.bars_after_repull,
        }
        for e in events
    ]
    pl.DataFrame(rows).write_csv(report_path)
    return report_path


__all__ = [
    "BulkLoadStats",
    "RepullEvent",
    "ingest_bulk_day",
]
