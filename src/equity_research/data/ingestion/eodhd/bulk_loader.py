"""Daily bulk-update orchestrator (step 4c).

One ``GET /eod-bulk-last-day/{EXCHANGE_GROUP}`` call returns the
latest-day bars for every security on the exchange (~50k rows for US).
We filter to securities with an active ``SecurityTicker``, append each
matched row to the year-partitioned parquet, and run a ratio-drift
sanity check that flags suspicious adjusted/raw movements.

What this module does **not** do:

* It does not auto-trigger per-ticker re-fetch of ``/eod`` history
  when a drift warning fires. Drift is logged + written to the report;
  a follow-up ``--mode prices --ticker X --refresh`` is the manual
  remediation. Auto-triggering would inflate quota use on noisy days.
* It does not insert securities. The bulk endpoint may return rows
  whose ``code`` is not in our ``security_tickers`` (delisted,
  filtered out by the universe scope, etc.); those are silently
  skipped and counted in ``rows_skipped_no_ticker``.

The sanity check tolerance (0.1%) was set per user directive
2026-05-09; tune via :func:`ingest_bulk_day` ``drift_tolerance``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.client import EodhdClient
from equity_research.data.ingestion.eodhd.parser import parse_bulk_bars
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

DEFAULT_DRIFT_TOLERANCE = 0.001  # 0.1%
_MIN_HISTORY_FOR_DRIFT = 2  # need today's bar + at least one prior bar


@dataclass(frozen=True, slots=True)
class DriftWarning:
    security_id: int
    ticker: str
    bar_date: date
    previous_ratio: float
    today_ratio: float
    drift: float


@dataclass
class BulkLoadStats:
    fetched_rows: int = 0
    matched_rows: int = 0
    rows_skipped_no_ticker: int = 0
    securities_updated: int = 0
    drift_warnings: list[DriftWarning] = field(default_factory=list)


def ingest_bulk_day(
    session: Session,
    *,
    client: EodhdClient,
    storage: PricesStorage,
    exchange_group: str = "US",
    bulk_date: date | None = None,
    drift_tolerance: float = DEFAULT_DRIFT_TOLERANCE,
    drift_report_dir: Path | None = None,
    force_refresh: bool = False,
) -> BulkLoadStats:
    """Pull bulk last-day, append matched rows to parquet, run drift check.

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

    # Group bars by security_id so we can write one upsert per ticker.
    by_security: dict[int, list[BulkBar]] = {}
    for security_id, bar in matched:
        by_security.setdefault(security_id, []).append(bar)

    for security_id, security_bars in by_security.items():
        frame = _bars_to_frame(security_id=security_id, bars=security_bars)
        if not frame.is_empty():
            storage.upsert_security(security_id=security_id, frame=frame)
            stats.securities_updated += 1

    # Ratio-drift sanity check
    drift_warnings = _check_drift(
        session=session,
        storage=storage,
        matched=matched,
        tolerance=drift_tolerance,
    )
    stats.drift_warnings = drift_warnings

    if drift_report_dir is not None and drift_warnings:
        _write_drift_report(drift_warnings, dir_path=drift_report_dir)

    if drift_warnings:
        _log.warning(
            "eodhd.bulk.drift_warnings",
            count=len(drift_warnings),
            sample=[{"ticker": w.ticker, "drift": round(w.drift, 6)} for w in drift_warnings[:5]],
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


def _check_drift(
    *,
    session: Session,
    storage: PricesStorage,
    matched: list[tuple[int, BulkBar]],
    tolerance: float,
) -> list[DriftWarning]:
    """For each matched bar, compare today's adj/close ratio to the
    previous bar's. Warn if the relative change exceeds ``tolerance``
    and there is no corporate action recorded inside the gap.
    """
    warnings: list[DriftWarning] = []
    for security_id, bar in matched:
        if bar.close == 0:
            continue
        history = storage.read_security(security_id)
        if history.height < _MIN_HISTORY_FOR_DRIFT:
            continue
        # The bar we just wrote is in `history`; pick the row immediately
        # before it for the comparison.
        before_today = history.filter(pl.col("date") < bar.date).sort("date")
        if before_today.height == 0:
            continue
        prev = before_today.tail(1).to_dicts()[0]
        if prev["close"] == 0:
            continue
        prev_ratio = float(prev["adjusted_close"]) / float(prev["close"])
        today_ratio = float(bar.adjusted_close) / float(bar.close)
        if prev_ratio == 0:
            continue
        drift = abs(today_ratio - prev_ratio) / prev_ratio
        if drift <= tolerance:
            continue
        # Drift exceeds tolerance — is it explained by a CA in the gap?
        gap_start = prev["date"]
        gap_end = bar.date
        explained = _has_ca_in_window(
            session,
            security_id=security_id,
            after=gap_start,
            up_to=gap_end,
        )
        if explained:
            continue
        warnings.append(
            DriftWarning(
                security_id=security_id,
                ticker=bar.code,
                bar_date=bar.date,
                previous_ratio=prev_ratio,
                today_ratio=today_ratio,
                drift=drift,
            )
        )
    return warnings


def _has_ca_in_window(
    session: Session,
    *,
    security_id: int,
    after: date,
    up_to: date,
) -> bool:
    """``True`` iff a stock_split or cash_dividend exists for ``security_id``
    with ``after < effective_date <= up_to``."""
    count = session.scalar(
        sa.select(sa.func.count(CorporateAction.action_id))
        .where(CorporateAction.security_id == security_id)
        .where(CorporateAction.effective_date > after)
        .where(CorporateAction.effective_date <= up_to)
        .where(
            CorporateAction.action_type.in_(
                [
                    CorporateActionType.stock_split.value,
                    CorporateActionType.cash_dividend.value,
                ]
            )
        )
    )
    return bool(count and count > 0)


def _write_drift_report(warnings: list[DriftWarning], *, dir_path: Path) -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    report_path = dir_path / f"drift_{today}.csv"
    rows = [
        {
            "security_id": w.security_id,
            "ticker": w.ticker,
            "bar_date": w.bar_date.isoformat(),
            "previous_ratio": round(w.previous_ratio, 8),
            "today_ratio": round(w.today_ratio, 8),
            "drift": round(w.drift, 8),
        }
        for w in warnings
    ]
    pl.DataFrame(rows).write_csv(report_path)
    return report_path


# Re-exported for callers that want to construct a custom bulk-date.
ONE_DAY = timedelta(days=1)


__all__ = [
    "DEFAULT_DRIFT_TOLERANCE",
    "ONE_DAY",
    "BulkLoadStats",
    "DriftWarning",
    "ingest_bulk_day",
]
