"""Mass backfill of EODHD prices for every active SecurityTicker.

Iterates the universe loaded by ``--mode universe`` and runs the
existing per-ticker prices loader for each one. Per-ticker errors
are logged and skipped (the next ticker continues). Each ticker
gets its own DB session so a partial failure does not roll back
prior writes.

Usage::

    uv run python -m scripts.backfill_all_prices [--limit N]
    uv run python -m scripts.backfill_all_prices --skip-cached  # don't re-pull cached JSON

Progress is logged every ``--progress-every`` tickers.
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass

import sqlalchemy as sa

from equity_research.config import get_settings
from equity_research.data.ingestion.eodhd.client import EodhdClient, EodhdHTTPError
from equity_research.data.ingestion.eodhd.prices_loader import (
    PricesIngestionError,
    ingest_prices_for_ticker,
)
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import Security, SecurityTicker
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)


@dataclass
class _Target:
    security_id: int
    ticker: str
    primary_exchange: str


def _list_targets(session: sa.orm.Session, limit: int | None) -> list[_Target]:
    rows = session.execute(
        sa.select(
            SecurityTicker.security_id,
            SecurityTicker.ticker,
            Security.primary_exchange,
        )
        .join(Security, SecurityTicker.security_id == Security.security_id)
        .where(SecurityTicker.valid_to.is_(None))
        .where(Security.primary_exchange.in_(("NYSE", "NASDAQ", "AMEX")))
        .order_by(SecurityTicker.security_id)
    ).all()
    targets = [
        _Target(security_id=int(sid), ticker=str(t), primary_exchange=str(ex))
        for sid, t, ex in rows
        if ex is not None
    ]
    if limit is not None:
        targets = targets[:limit]
    return targets


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)

    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)

    with session_scope() as session:
        targets = _list_targets(session, args.limit)

    total = len(targets)
    print(f"Backfilling prices for {total:,} active SecurityTickers.")
    if total == 0:
        return 0

    failures: list[tuple[str, str]] = []
    started = time.monotonic()

    with EodhdClient() as client:
        for i, target in enumerate(targets, start=1):
            try:
                with session_scope() as session:
                    ingest_prices_for_ticker(
                        session,
                        client=client,
                        storage=storage,
                        ticker=target.ticker,
                        exchange_group="US",
                        primary_exchange=target.primary_exchange,
                        from_date=args.from_date,
                        force_refresh=False,
                    )
            except (EodhdHTTPError, PricesIngestionError) as exc:
                failures.append((target.ticker, str(exc)))
                _log.warning(
                    "backfill.skip",
                    ticker=target.ticker,
                    error=str(exc),
                )
            except Exception as exc:
                failures.append((target.ticker, repr(exc)))
                _log.exception("backfill.unexpected", ticker=target.ticker)

            if i % args.progress_every == 0 or i == total:
                elapsed = time.monotonic() - started
                rate = i / elapsed if elapsed > 0 else 0.0
                remaining = (total - i) / rate if rate > 0 else 0.0
                print(
                    f"  [{i:5d} / {total}]  "
                    f"elapsed={elapsed:6.1f}s  "
                    f"rate={rate:5.2f}/s  "
                    f"ETA={remaining / 60:5.1f}m  "
                    f"failures={len(failures)}"
                )

    print(f"\nDone. Successes: {total - len(failures):,} / {total:,}; failures: {len(failures):,}.")
    if failures:
        print("First few failures:")
        for ticker, msg in failures[:10]:
            print(f"  {ticker}: {msg[:120]}")
    return 0 if not failures else 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mass backfill EODHD prices for every active SecurityTicker."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap the number of tickers (useful for smoke tests).",
    )
    parser.add_argument(
        "--from",
        dest="from_date",
        default=None,
        help="Lower bound on /eod history (ISO YYYY-MM-DD; default: full history).",
    )
    parser.add_argument(
        "--progress-every",
        type=int,
        default=100,
        help="Log progress every N tickers (default: 100).",
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
