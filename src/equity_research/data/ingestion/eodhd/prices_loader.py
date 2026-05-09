"""Per-ticker prices ingestion orchestrator (step 4b).

For one ``ticker.exchange_group`` pair this module:

1. Fetches raw daily bars (``/eod``), the full split history
   (``/splits``), and the full dividend history (``/div``) from
   EODHD, all via the cached HTTP client.
2. Resolves the EODHD ticker to an internal ``security_id`` via the
   ``security_tickers`` history table (must be populated by the
   step-4a universe loader first).
3. Persists splits + dividends to ``corporate_actions`` (idempotent).
4. Writes the bar history to year-partitioned parquet via
   :class:`.storage.PricesStorage`. The ``adjusted_close`` column is
   the vendor-supplied value from ``/eod``.
5. Refines the security's ``delisting_date`` and the closed
   ``security_tickers`` placeholder (inserted by 4a for delisted
   issuers without ISIN) to match the actual first/last trading
   days observed in ``/eod``.

**Adjusted close strategy (per user directive 2026-05-09):** trust
EODHD's ``adjusted_close`` for now and let ``/splits`` + ``/div`` be
the authoritative CA inputs. Step 4c adds the daily-bulk updater and
a ratio-drift sanity check that catches vendor bugs / ingestion gaps.
Self-recomputation from raw + CA history (the CRSP-style engine in
:mod:`.adjustments`) is built and tested but is deferred to a Phase-2
audit pass; it is not on the daily hot path.

This module is the single per-ticker unit of work. The CLI iterates
over a roster of issuers; per-ticker errors are reported but do not
abort the batch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.ca_loader import (
    CaLoadStats,
    persist_corporate_actions,
)
from equity_research.data.ingestion.eodhd.client import EodhdClient
from equity_research.data.ingestion.eodhd.parser import (
    parse_dividends,
    parse_eod_bars,
    parse_splits,
)
from equity_research.data.ingestion.eodhd.schema import EodBar
from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage
from equity_research.data.storage.models import Security, SecurityTicker
from equity_research.logging import get_logger

_log = get_logger(__name__)


class PricesIngestionError(RuntimeError):
    """The pipeline can't proceed for this ticker (e.g. no matching security)."""


@dataclass
class PricesIngestStats:
    ticker: str
    primary_exchange: str
    security_id: int
    bars: int = 0
    years_touched: list[int] = field(default_factory=list)
    ca: CaLoadStats = field(default_factory=CaLoadStats)
    delisting_date_refined: bool = False
    ticker_window_refined: bool = False


def ingest_prices_for_ticker(
    session: Session,
    *,
    client: EodhdClient,
    storage: PricesStorage,
    ticker: str,
    exchange_group: str,
    primary_exchange: str,
    from_date: str | None = None,
    to_date: str | None = None,
    force_refresh: bool = False,
) -> PricesIngestStats:
    """Run the full per-ticker pipeline. Returns counters for the run.

    Caller owns the session lifecycle (commit / rollback). This
    function flushes the session between stages so each stage sees the
    writes of the previous one (CA inserts must be visible to the
    adjustment-event reader).
    """
    security = _resolve_security(session, ticker=ticker, primary_exchange=primary_exchange)
    if security is None:
        raise PricesIngestionError(
            f"no security for ticker={ticker!r} on exchange={primary_exchange!r}; "
            "run the universe loader (--mode universe) first"
        )

    eod_raw = client.fetch_eod(
        ticker,
        exchange_group,
        from_date=from_date,
        to_date=to_date,
        force_refresh=force_refresh,
    )
    splits_raw = client.fetch_splits(ticker, exchange_group, force_refresh=force_refresh)
    div_raw = client.fetch_dividends(ticker, exchange_group, force_refresh=force_refresh)

    bars = parse_eod_bars(eod_raw)
    splits = parse_splits(splits_raw)
    dividends = parse_dividends(div_raw)

    if not bars:
        _log.warning(
            "eodhd.prices.empty_eod",
            ticker=ticker,
            primary_exchange=primary_exchange,
        )

    ca_stats = persist_corporate_actions(
        session,
        security_id=security.security_id,
        splits=splits,
        dividends=dividends,
    )
    session.flush()

    frame = _build_frame(security_id=security.security_id, ticker=ticker, bars=bars)
    if frame.height > 0:
        years_touched = storage.upsert_security(security_id=security.security_id, frame=frame)
    else:
        years_touched = []

    refined_delisting = _refine_delisting_date(security, bars)
    refined_ticker = _refine_ticker_window(session, security, ticker=ticker, bars=bars)

    stats = PricesIngestStats(
        ticker=ticker,
        primary_exchange=primary_exchange,
        security_id=security.security_id,
        bars=len(bars),
        years_touched=years_touched,
        ca=ca_stats,
        delisting_date_refined=refined_delisting,
        ticker_window_refined=refined_ticker,
    )
    _log.info(
        "eodhd.prices.ingested",
        ticker=ticker,
        primary_exchange=primary_exchange,
        security_id=security.security_id,
        bars=stats.bars,
        years_touched=stats.years_touched,
        splits_inserted=ca_stats.splits_inserted,
        dividends_inserted=ca_stats.dividends_inserted,
    )
    return stats


# ----- internals -----


def _resolve_security(
    session: Session,
    *,
    ticker: str,
    primary_exchange: str,
) -> Security | None:
    """Match by (ticker, primary_exchange), preferring active intervals."""
    row = session.scalars(
        sa.select(SecurityTicker)
        .join(Security, SecurityTicker.security_id == Security.security_id)
        .where(SecurityTicker.ticker == ticker)
        .where(Security.primary_exchange == primary_exchange)
        .order_by(
            SecurityTicker.valid_to.is_(None).desc(),
            SecurityTicker.valid_from.desc(),
        )
        .limit(1)
    ).first()
    return row.security if row is not None else None


def _build_frame(
    *,
    security_id: int,
    ticker: str,
    bars: list[EodBar],
) -> pl.DataFrame:
    if not bars:
        return pl.DataFrame(schema=PRICES_SCHEMA)
    return pl.DataFrame(
        {
            "security_id": [security_id] * len(bars),
            "ticker": [ticker] * len(bars),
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


def _refine_delisting_date(
    security: Security,
    bars: list[EodBar],
) -> bool:
    """If the security carries a placeholder delisting_date (set by 4a),
    refine it to the date of the last observed bar.

    Returns True iff a write occurred.
    """
    if security.delisting_date is None or not bars:
        return False
    last_bar_date = bars[-1].date
    if last_bar_date < security.delisting_date:
        security.delisting_date = last_bar_date
        return True
    return False


def _refine_ticker_window(
    session: Session,
    security: Security,
    *,
    ticker: str,
    bars: list[EodBar],
) -> bool:
    """Refine the ticker interval bounds from real /eod history.

    Two cases, in order of precedence:

    1. Active issuer — there is an open ``SecurityTicker`` row
       (``valid_to IS NULL``). Universe and EDGAR loaders write a
       far-past sentinel into ``valid_from`` because they have no
       trading-window date. We tighten it to the first observed /eod
       bar so PIT lookups by ticker for any date in the trading window
       resolve correctly.
    2. Delisted issuer without ISIN — 4a wrote a one-day placeholder
       closed interval. We expand it to ``[first_bar, last_bar + 1 day)``.
    """
    if not bars:
        return False
    first_bar = bars[0].date
    last_bar = bars[-1].date

    open_row = session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == security.security_id)
        .where(SecurityTicker.ticker == ticker)
        .where(SecurityTicker.valid_to.is_(None))
        .limit(1)
    ).first()
    if open_row is not None:
        if open_row.valid_from == first_bar:
            return False
        open_row.valid_from = first_bar
        return True

    one_day_interval: sa.ColumnElement[object] = sa.literal_column("interval '1 day'")
    placeholder = session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == security.security_id)
        .where(SecurityTicker.ticker == ticker)
        .where(SecurityTicker.valid_to.is_not(None))
        .where(SecurityTicker.valid_to == SecurityTicker.valid_from + one_day_interval)
        .order_by(SecurityTicker.valid_from.desc())
        .limit(1)
    ).first()
    if placeholder is None:
        return False

    placeholder.valid_from = first_bar
    placeholder.valid_to = last_bar + timedelta(days=1)
    return True


__all__ = [
    "PricesIngestStats",
    "PricesIngestionError",
    "ingest_prices_for_ticker",
]
