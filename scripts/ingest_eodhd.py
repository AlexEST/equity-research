"""CLI entry point for the EODHD ingestion pipeline.

Step 4a only ships ``--mode universe``. Later step-4 slices add
``prices``, ``ca``, and ``bulk`` modes.

Examples
--------

Ingest the US universe (active + delisted, filtered to NYSE/NASDAQ/AMEX
common + preferred) into the dev database::

    uv run python -m scripts.ingest_eodhd --mode universe --exchange-group US

Force a re-fetch from EODHD (bypass on-disk cache)::

    uv run python -m scripts.ingest_eodhd --mode universe --refresh
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from equity_research.data.ingestion.eodhd import EodhdClient, EodhdHTTPError
from equity_research.data.ingestion.eodhd.universe import UniverseLoadStats, load_universe
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)

_MODES = ("universe",)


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
        "--refresh",
        action="store_true",
        help="Bypass the on-disk JSON cache and re-fetch from EODHD.",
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


if __name__ == "__main__":
    sys.exit(main())
