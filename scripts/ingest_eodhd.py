"""CLI entry point for the EODHD ingestion pipeline.

Modes:

* ``--mode universe`` (4a): fetch ``/exchange-symbol-list/{GROUP}`` and
  upsert ``securities`` + ``security_tickers``.
* ``--mode prices`` (4b): per-ticker backfill of ``/eod`` + ``/splits``
  + ``/div``; persist CAs to the bitemporal store and write
  year-partitioned parquet with vendor adjusted close.
* ``--mode bulk`` (4c): one ``/eod-bulk-last-day/{GROUP}`` call ->
  append today's bar for every active SecurityTicker; for any security
  with a known corporate action in the gap to the previously persisted
  bar, re-pull per-ticker history (``/eod`` + ``/splits`` + ``/div``)
  with ``force_refresh=True`` and record a row in ``reports/repull_*.csv``.
* ``--mode sanity-edgar`` (4c): join EDGAR shares_outstanding facts
  against parquet prices and emit a CSV self-consistency report.

Examples
--------

Step 4a::

    uv run python -m scripts.ingest_eodhd --mode universe --exchange-group US

Step 4b — full SAMPLE_ROSTER backfill::

    uv run python -m scripts.ingest_eodhd --mode prices

Step 4c — daily bulk update::

    uv run python -m scripts.ingest_eodhd --mode bulk

Step 4c — EDGAR-internal sanity report::

    uv run python -m scripts.ingest_eodhd --mode sanity-edgar
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from equity_research.config import get_settings
from equity_research.data.ingestion.eodhd import (
    SAMPLE_ROSTER,
    EodhdClient,
    EodhdHTTPError,
    PricesIngestionError,
    PricesIngestStats,
    PricesStorage,
)
from equity_research.data.ingestion.eodhd.bulk_loader import (
    BulkLoadStats,
    ingest_bulk_day,
)
from equity_research.data.ingestion.eodhd.prices_loader import ingest_prices_for_ticker
from equity_research.data.ingestion.eodhd.sanity_edgar import (
    SanityStats,
    run_edgar_sanity_check,
)
from equity_research.data.ingestion.eodhd.universe import UniverseLoadStats, load_universe
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)

_MODES = ("universe", "prices", "bulk", "sanity-edgar")
_DEFAULT_REPORTS_DIR = Path("reports")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingest market data from EODHD into the bitemporal store.",
    )
    parser.add_argument(
        "--mode",
        choices=_MODES,
        required=True,
        help="Which slice of the EODHD pipeline to run.",
    )
    parser.add_argument(
        "--exchange-group",
        default="US",
        help="EODHD exchange group code (default: US).",
    )
    parser.add_argument(
        "--ticker",
        action="append",
        help=(
            "EODHD ticker code (e.g. AAPL). May be passed multiple times. "
            "If omitted in --mode prices, the curated SAMPLE_ROSTER is used."
        ),
    )
    parser.add_argument(
        "--primary-exchange",
        action="append",
        help=(
            "Primary exchange (NYSE / NASDAQ / AMEX) for the matching --ticker. "
            "Must be passed once per --ticker, in the same order."
        ),
    )
    parser.add_argument(
        "--from",
        dest="from_date",
        help="Lower bound on /eod history (ISO YYYY-MM-DD).",
    )
    parser.add_argument(
        "--to",
        dest="to_date",
        help="Upper bound on /eod history (ISO YYYY-MM-DD).",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Bypass the on-disk JSON cache and re-fetch from EODHD.",
    )
    parser.add_argument(
        "--commit-per-ticker",
        action="store_true",
        help=(
            "Commit after each ticker instead of one transaction for the batch. "
            "Use when a network failure mid-batch should not drop earlier writes."
        ),
    )
    parser.add_argument(
        "--bulk-date",
        help="Pin the bulk session to ISO YYYY-MM-DD (default: latest).",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=_DEFAULT_REPORTS_DIR,
        help="Where bulk re-pull / sanity reports are written (default: ./reports).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)

    if args.mode == "universe":
        return _run_universe(
            exchange_group=args.exchange_group,
            force_refresh=args.refresh,
        )
    if args.mode == "prices":
        return _run_prices(args)
    if args.mode == "bulk":
        return _run_bulk(args)
    if args.mode == "sanity-edgar":
        return _run_sanity_edgar(args)
    raise AssertionError(f"unhandled mode: {args.mode}")


def _run_universe(*, exchange_group: str, force_refresh: bool) -> int:
    try:
        with EodhdClient() as client, session_scope() as session:
            stats = load_universe(
                session,
                client=client,
                exchange_group=exchange_group,
                force_refresh=force_refresh,
            )
    except EodhdHTTPError as exc:
        _log.error("eodhd.universe.http_failed", error=str(exc))
        print(f"EODHD HTTP error: {exc}", file=sys.stderr)
        return 1
    except Exception:
        _log.exception("eodhd.universe.failed")
        raise
    _print_universe_summary(stats)
    return 0


def _run_prices(args: argparse.Namespace) -> int:
    targets = _resolve_targets(args)
    if not targets:
        print("No tickers to ingest.", file=sys.stderr)
        return 2

    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)

    summaries: list[PricesIngestStats] = []
    failures: list[tuple[str, str]] = []

    with EodhdClient() as client:
        if args.commit_per_ticker:
            for ticker, primary_exchange in targets:
                _ingest_one_ticker(
                    client=client,
                    storage=storage,
                    ticker=ticker,
                    primary_exchange=primary_exchange,
                    exchange_group=args.exchange_group,
                    from_date=args.from_date,
                    to_date=args.to_date,
                    force_refresh=args.refresh,
                    summaries=summaries,
                    failures=failures,
                )
        else:
            with session_scope() as session:
                for ticker, primary_exchange in targets:
                    try:
                        summaries.append(
                            ingest_prices_for_ticker(
                                session,
                                client=client,
                                storage=storage,
                                ticker=ticker,
                                exchange_group=args.exchange_group,
                                primary_exchange=primary_exchange,
                                from_date=args.from_date,
                                to_date=args.to_date,
                                force_refresh=args.refresh,
                            )
                        )
                    except (EodhdHTTPError, PricesIngestionError) as exc:
                        failures.append((ticker, str(exc)))
                        _log.error(
                            "eodhd.prices.failed",
                            ticker=ticker,
                            primary_exchange=primary_exchange,
                            error=str(exc),
                        )

    _print_prices_summary(summaries, failures)
    return 0 if not failures else 1


def _ingest_one_ticker(
    *,
    client: EodhdClient,
    storage: PricesStorage,
    ticker: str,
    primary_exchange: str,
    exchange_group: str,
    from_date: str | None,
    to_date: str | None,
    force_refresh: bool,
    summaries: list[PricesIngestStats],
    failures: list[tuple[str, str]],
) -> None:
    try:
        with session_scope() as session:
            summaries.append(
                ingest_prices_for_ticker(
                    session,
                    client=client,
                    storage=storage,
                    ticker=ticker,
                    exchange_group=exchange_group,
                    primary_exchange=primary_exchange,
                    from_date=from_date,
                    to_date=to_date,
                    force_refresh=force_refresh,
                )
            )
    except (EodhdHTTPError, PricesIngestionError) as exc:
        failures.append((ticker, str(exc)))
        _log.error(
            "eodhd.prices.failed",
            ticker=ticker,
            primary_exchange=primary_exchange,
            error=str(exc),
        )


def _resolve_targets(args: argparse.Namespace) -> list[tuple[str, str]]:
    if args.ticker:
        if not args.primary_exchange or len(args.primary_exchange) != len(args.ticker):
            raise SystemExit(
                "When passing --ticker explicitly, also pass --primary-exchange "
                "the same number of times (one per ticker, in the same order)."
            )
        return list(zip(args.ticker, args.primary_exchange, strict=True))
    return [(issuer.ticker, issuer.primary_exchange) for issuer in SAMPLE_ROSTER]


def _print_universe_summary(stats: UniverseLoadStats) -> None:
    print(
        "Universe: "
        f"fetched active={stats.fetched_active}, delisted={stats.fetched_delisted}; "
        f"after filter={stats.after_filter}; "
        f"securities inserted={stats.securities_inserted}, "
        f"updated={stats.securities_updated}; "
        f"tickers inserted={stats.tickers_inserted}, "
        f"closed={stats.tickers_closed}; "
        f"delistings recorded={stats.delistings_recorded}."
    )
    if stats.skipped_duplicate_isin:
        print(
            f"Warning: {len(stats.skipped_duplicate_isin)} symbol(s) shipped an ISIN that "
            f"differs from the existing security's ISIN; not overwritten. "
            f"First few: {stats.skipped_duplicate_isin[:5]}"
        )


def _print_prices_summary(
    summaries: Sequence[PricesIngestStats],
    failures: Sequence[tuple[str, str]],
) -> None:
    total_bars = sum(s.bars for s in summaries)
    total_splits = sum(s.ca.splits_inserted for s in summaries)
    total_divs = sum(s.ca.dividends_inserted for s in summaries)
    print(
        f"Prices: ingested {len(summaries)} ticker(s); "
        f"{total_bars} bars total; "
        f"{total_splits} split rows + {total_divs} dividend rows newly inserted."
    )
    refined = [s.ticker for s in summaries if s.delisting_date_refined or s.ticker_window_refined]
    if refined:
        print(f"Refined delisting/ticker windows for: {', '.join(refined)}")
    if failures:
        print(f"Failures: {len(failures)}")
        for ticker, msg in failures:
            print(f"  {ticker}: {msg}")


def _print_bulk_summary(stats: BulkLoadStats) -> None:
    print(
        f"Bulk: fetched={stats.fetched_rows}, matched={stats.matched_rows}, "
        f"skipped (no ticker)={stats.rows_skipped_no_ticker}, "
        f"securities updated={stats.securities_updated}; "
        f"re-pulls triggered={len(stats.repull_events)}."
    )
    for e in stats.repull_events[:10]:
        print(
            f"  repull {e.ticker:8s} bar={e.bar_date} "
            f"ca={e.ca_action_type} eff={e.ca_effective_date} "
            f"bars={e.bars_after_repull}"
        )


def _print_sanity_summary(stats: SanityStats) -> None:
    print(
        f"EDGAR sanity: rows={stats.rows_written}, "
        f"securities w/o prices={stats.securities_with_no_prices}; "
        f"report={stats.output_path}"
    )


def _run_bulk(args: argparse.Namespace) -> int:
    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)
    bulk_date = date.fromisoformat(args.bulk_date) if args.bulk_date else None
    try:
        with EodhdClient() as client, session_scope() as session:
            stats = ingest_bulk_day(
                session,
                client=client,
                storage=storage,
                exchange_group=args.exchange_group,
                bulk_date=bulk_date,
                report_dir=args.reports_dir,
                force_refresh=args.refresh,
            )
    except EodhdHTTPError as exc:
        _log.error("eodhd.bulk.http_failed", error=str(exc))
        print(f"EODHD HTTP error: {exc}", file=sys.stderr)
        return 1
    _print_bulk_summary(stats)
    return 0


def _run_sanity_edgar(args: argparse.Namespace) -> int:
    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)
    with session_scope() as session:
        stats = run_edgar_sanity_check(session, storage, output_dir=args.reports_dir)
    _print_sanity_summary(stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
