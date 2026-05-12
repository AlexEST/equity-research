"""CLI entry point for the EDGAR ingestion pipeline.

Examples
--------

Ingest the curated sample roster (eight issuers) into the dev database::

    uv run python -m scripts.ingest_edgar

Refresh AAPL only, bypassing the on-disk cache::

    uv run python -m scripts.ingest_edgar --cik 320193 --refresh

Ingest a custom list, committing each CIK independently so a single
network blip doesn't drop the whole batch::

    uv run python -m scripts.ingest_edgar --cik 320193 --cik 789019 --commit-per-cik

Ingest the full backfill scope produced by ``scripts.select_backfill_scope``::

    uv run python -m scripts.ingest_edgar \
        --cik-file data/edgar_backfill_scope.csv --commit-per-cik

Run-by-run output is structured JSON via :mod:`equity_research.logging`;
the CLI prints a short human summary at the end.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from pathlib import Path

from equity_research.data.ingestion.edgar import (
    SAMPLE_ROSTER,
    EdgarClient,
    EdgarHTTPError,
    EdgarLoader,
    IngestionStats,
)
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingest fundamentals from SEC EDGAR into the bitemporal store.",
    )
    parser.add_argument(
        "--cik",
        type=int,
        action="append",
        help=(
            "CIK to ingest (omit '--cik' to ingest the curated SAMPLE_ROSTER, "
            "unless --cik-file is supplied). May be passed multiple times."
        ),
    )
    parser.add_argument(
        "--cik-file",
        type=Path,
        default=None,
        help=(
            "CSV file with a 'cik' column to ingest. The output format of "
            "``scripts.select_backfill_scope`` is compatible. Other columns "
            "are ignored. Combines with --cik (de-duplicated)."
        ),
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Bypass the on-disk JSON cache and re-fetch from EDGAR.",
    )
    parser.add_argument(
        "--commit-per-cik",
        action="store_true",
        help=(
            "Commit after each CIK instead of one transaction for the batch. "
            "Use when a network failure mid-batch should not drop earlier CIKs."
        ),
    )
    return parser


def _load_ciks_from_file(path: Path) -> list[int]:
    """Read CIKs from a CSV file (any 'cik' column, header required).

    Zero-padded strings ("0000320193"), plain integers ("320193"), and
    mixed casing all work. Empty rows / non-integer values are skipped
    with a warning rather than aborting the run.
    """
    if not path.exists():
        raise FileNotFoundError(f"--cik-file path does not exist: {path}")
    ciks: list[int] = []
    seen: set[int] = set()
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or "cik" not in reader.fieldnames:
            raise ValueError(
                f"--cik-file {path} must have a header with a 'cik' column; "
                f"found: {reader.fieldnames}"
            )
        for row_no, row in enumerate(reader, start=2):
            raw = (row.get("cik") or "").strip().lstrip("0")
            if not raw:
                continue
            try:
                cik = int(raw)
            except ValueError:
                _log.warning(
                    "edgar.ingest.cik_file_bad_row",
                    path=str(path),
                    row=row_no,
                    raw=row.get("cik"),
                )
                continue
            if cik in seen:
                continue
            seen.add(cik)
            ciks.append(cik)
    _log.info("edgar.ingest.cik_file_loaded", path=str(path), count=len(ciks))
    return ciks


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)

    seen: set[int] = set()
    ciks: list[int] = []
    if args.cik:
        for cik in args.cik:
            if cik not in seen:
                seen.add(cik)
                ciks.append(cik)
    if args.cik_file:
        for cik in _load_ciks_from_file(args.cik_file):
            if cik not in seen:
                seen.add(cik)
                ciks.append(cik)
    if not ciks:
        ciks = [issuer.cik for issuer in SAMPLE_ROSTER]

    summaries: list[IngestionStats] = []
    failures: list[tuple[int, str]] = []

    with EdgarClient() as client:
        if args.commit_per_cik:
            for cik in ciks:
                _ingest_one(cik, client, args.refresh, summaries, failures)
        else:
            with session_scope() as session:
                loader = EdgarLoader(session=session, client=client)
                for cik in ciks:
                    try:
                        summaries.append(loader.ingest_cik(cik, force_refresh=args.refresh))
                    except EdgarHTTPError as exc:
                        failures.append((cik, str(exc)))
                        _log.error("edgar.ingest.http_failed", cik=cik, error=str(exc))

    _print_summary(summaries, failures)
    return 0 if not failures else 1


def _ingest_one(
    cik: int,
    client: EdgarClient,
    force_refresh: bool,
    summaries: list[IngestionStats],
    failures: list[tuple[int, str]],
) -> None:
    """Run one CIK in its own transaction (commit-per-cik mode)."""
    try:
        with session_scope() as session:
            loader = EdgarLoader(session=session, client=client)
            summaries.append(loader.ingest_cik(cik, force_refresh=force_refresh))
    except EdgarHTTPError as exc:
        failures.append((cik, str(exc)))
        _log.error("edgar.ingest.http_failed", cik=cik, error=str(exc))
    except Exception as exc:  # top-level CLI catch
        failures.append((cik, str(exc)))
        _log.exception("edgar.ingest.failed", cik=cik)


def _print_summary(
    summaries: Sequence[IngestionStats], failures: Sequence[tuple[int, str]]
) -> None:
    total_inserted = sum(s.facts_inserted for s in summaries)
    total_restated = sum(s.restatements_marked for s in summaries)
    total_tickers = sum(s.tickers_added for s in summaries)
    print(
        f"Ingested {len(summaries)} CIK(s): "
        f"{total_inserted} facts inserted, "
        f"{total_restated} restatements marked, "
        f"{total_tickers} new ticker rows."
    )
    if failures:
        print(f"Failures: {len(failures)}")
        for cik, msg in failures:
            print(f"  CIK {cik:010d}: {msg}")


if __name__ == "__main__":
    sys.exit(main())
