"""EDGAR-internal sanity check (step 4c).

For every (security, filing) where EDGAR shipped ``shares_outstanding``,
join against the parquet price history and emit a CSV with::

    security_id, ticker, period_end, filing_date, shares,
    close_at_period_end, close_at_filing_date,
    market_cap_at_period_end, market_cap_at_filing_date

The check answers two related questions a researcher tends to ask:

* "Does our fundamentals join line up with our price feed?" — both
  market-cap columns should be in a sensible range for the issuer.
* "Is there a meaningful gap between period_end and filing_date that
  shifted the implied market cap?" — visible as a ratio between the
  two market-cap columns.

This is **not** an EDGAR-vs-EODHD diff (we don't have EODHD
fundamentals on the All World Extended plan; see ``data-sources.md``).
It's a self-consistency report that catches join bugs and broken
ticker→security_id resolution.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import (
    FundamentalsFact,
    MetricDefinition,
    Security,
)
from equity_research.logging import get_logger

_log = get_logger(__name__)

_SHARES_METRIC = "shares_outstanding"


@dataclass
class SanityStats:
    rows_written: int = 0
    output_path: Path | None = None
    securities_with_no_prices: int = 0


def run_edgar_sanity_check(
    session: Session,
    storage: PricesStorage,
    *,
    output_dir: Path,
) -> SanityStats:
    """Materialize the sanity report. Returns counters + the output path."""
    facts = session.execute(
        sa.select(FundamentalsFact, Security)
        .join(MetricDefinition, FundamentalsFact.metric_id == MetricDefinition.metric_id)
        .join(Security, FundamentalsFact.security_id == Security.security_id)
        .where(MetricDefinition.name == _SHARES_METRIC)
        .order_by(Security.security_id, FundamentalsFact.period_end)
    ).all()

    # Group facts by security so we can read each security's price
    # history exactly once (parquet read is the dominant cost).
    by_security: dict[int, list[FundamentalsFact]] = {}
    name_by_security: dict[int, tuple[str, str]] = {}
    for fact, security in facts:
        by_security.setdefault(security.security_id, []).append(fact)
        if security.security_id not in name_by_security:
            name_by_security[security.security_id] = (
                security.name,
                _resolve_display_ticker(security),
            )

    rows: list[dict[str, object]] = []
    securities_with_no_prices = 0

    for security_id, sec_facts in by_security.items():
        history = storage.read_security(security_id)
        if history.is_empty():
            securities_with_no_prices += 1
            continue
        sec_name, sec_ticker = name_by_security[security_id]
        for fact in sec_facts:
            shares = float(fact.value)
            close_period = _close_at_or_before(history, fact.period_end)
            close_filing = _close_at_or_before(history, fact.filing_date)
            rows.append(
                {
                    "security_id": security_id,
                    "ticker": sec_ticker,
                    "name": sec_name,
                    "period_end": fact.period_end.isoformat(),
                    "filing_date": fact.filing_date.isoformat(),
                    "is_restatement": fact.is_restatement,
                    "shares_outstanding": shares,
                    "close_at_period_end": close_period,
                    "close_at_filing_date": close_filing,
                    "market_cap_at_period_end": (
                        close_period * shares if close_period is not None else None
                    ),
                    "market_cap_at_filing_date": (
                        close_filing * shares if close_filing is not None else None
                    ),
                }
            )

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"edgar_sanity_{date.today().isoformat()}.csv"
    pl.DataFrame(rows).write_csv(output_path)

    _log.info(
        "eodhd.sanity.edgar.complete",
        rows_written=len(rows),
        output=str(output_path),
        securities_with_no_prices=securities_with_no_prices,
    )
    return SanityStats(
        rows_written=len(rows),
        output_path=output_path,
        securities_with_no_prices=securities_with_no_prices,
    )


# ----- internals -----


def _close_at_or_before(history: pl.DataFrame, target: date) -> float | None:
    """Latest ``close`` on or before ``target`` (None if no prior bar)."""
    sliced = history.filter(pl.col("date") <= target).sort("date").tail(1)
    if sliced.is_empty():
        return None
    return float(sliced["close"][0])


def _resolve_display_ticker(security: Security) -> str:
    """Pick a ticker to put in the report column.

    Prefers the active ticker (valid_to is None); falls back to the
    most recently opened interval; last resort is "?". Reads
    ``security.tickers`` (lazy-loaded by SQLAlchemy).
    """
    if not security.tickers:
        return "?"
    # Prefer active.
    for t in security.tickers:
        if t.valid_to is None:
            return t.ticker
    # Else the latest-opened.
    latest = max(security.tickers, key=lambda t: t.valid_from)
    return latest.ticker


__all__ = ["SanityStats", "run_edgar_sanity_check"]
