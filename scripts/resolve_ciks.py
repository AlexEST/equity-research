"""Populate ``securities.cik`` for the EODHD-loaded universe.

The EDGAR loader keys on ``cik`` — see
:mod:`equity_research.data.ingestion.edgar.cik_resolver` for the why
and the matching strategy. This script is the operator entry point:
it scopes the candidate set (common+preferred only, real price
history in the validation window, passes the basic liquidity filter
on at least one date), runs :class:`CikResolver` against the SEC
registry + override file, and either prints a coverage report
(``--dry-run``, default) or updates ``securities.cik`` (``--apply``).

Run::

    uv run python -m scripts.resolve_ciks                 # dry-run
    uv run python -m scripts.resolve_ciks --apply         # commit UPDATEs
    uv run python -m scripts.resolve_ciks --refresh-sec   # re-pull SEC file

The dry-run report is JSON on stdout — suitable for piping into ``jq``
to inspect the unresolved-by-reason breakdown.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.config import get_settings
from equity_research.data.ingestion.edgar.cik_resolver import (
    CikResolution,
    CikResolver,
    SecurityIdentifiers,
    Source,
    fetch_sec_ticker_registry,
    load_overrides,
)
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import Security, SecurityTicker
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)

_SCOPED_ASSET_TYPES: frozenset[str] = frozenset({"common_stock", "preferred_stock"})

# Universe-rule defaults: documented as a "scope filter", not the
# universe rule itself. The point is to skip securities that can
# never matter for our backtest window, so the resolver run stays
# small and the coverage report stays meaningful.
_DEFAULT_WINDOW_START = date(2010, 1, 1)
_DEFAULT_WINDOW_END = date(2024, 12, 31)
_DEFAULT_MIN_DAYS = 252
_DEFAULT_MIN_PRICE = 5.0
_DEFAULT_MIN_ADV = 5_000_000.0  # 60-day dollar volume floor
_ADV_WINDOW = 60
_UNRESOLVED_SAMPLE_CAP = 20


@dataclass(frozen=True, slots=True)
class ScopeStats:
    n_total_securities: int
    n_passed_asset_type: int
    n_passed_history: int
    n_passed_basic_filter: int


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()

    _log.info(
        "resolve_ciks.start",
        window=f"{args.window_start.isoformat()}..{args.window_end.isoformat()}",
        min_days=args.min_days,
        min_price=args.min_price,
        min_adv=args.min_adv,
        apply=args.apply,
    )

    storage = PricesStorage(settings.parquet_dir)
    registry = fetch_sec_ticker_registry(force_refresh=args.refresh_sec)
    overrides = load_overrides(args.overrides_path)
    _log.info(
        "resolve_ciks.registry_loaded",
        sec_tickers=len(registry.by_ticker),
        overrides=len(overrides),
    )

    with session_scope() as session:
        scope_ids, scope_stats = _scope_security_ids(
            session=session,
            storage=storage,
            window_start=args.window_start,
            window_end=args.window_end,
            min_days=args.min_days,
            min_price=args.min_price,
            min_adv=args.min_adv,
        )
        _log.info(
            "resolve_ciks.scope_done",
            n_total=scope_stats.n_total_securities,
            n_asset_type=scope_stats.n_passed_asset_type,
            n_history=scope_stats.n_passed_history,
            n_basic_filter=scope_stats.n_passed_basic_filter,
            n_scoped=len(scope_ids),
        )

        identities = _gather_identities(session, scope_ids)
        resolver = CikResolver(registry, overrides=overrides)
        resolutions = [resolver.resolve(ident) for ident in identities]
        report = _build_coverage_report(resolutions, scope_stats)
        print(json.dumps(report, indent=2))

        if args.apply:
            n_updated = _apply_resolutions(session, resolutions)
            _log.info("resolve_ciks.applied", n_updated=n_updated)
            print(f"\nApplied {n_updated} CIK updates to the database.", file=sys.stderr)

    return 0


# ----- scope filter ------------------------------------------------------


def _scope_security_ids(
    *,
    session: Session,
    storage: PricesStorage,
    window_start: date,
    window_end: date,
    min_days: int,
    min_price: float,
    min_adv: float,
) -> tuple[list[int], ScopeStats]:
    """Identify securities that *could* matter for the validation window.

    Three predicates, applied in order so the cheaper ones cull first:

    1. ``asset_type`` is common or preferred. Hits the index on the
       Postgres column directly — no parquet scan.
    2. At least ``min_days`` trading bars fall inside the window.
       Requires scanning the year-partitioned parquet files but only
       reading the ``security_id`` + ``date`` columns.
    3. There exists at least one date in the window where
       ``adjusted_close >= min_price`` AND the trailing 60-day mean
       of ``adjusted_close * volume`` >= ``min_adv``. Same files,
       additional columns.

    Returning a sorted list keeps downstream batches reproducible.
    """
    asset_type_ids: set[int] = {
        row[0]
        for row in session.execute(
            sa.select(Security.security_id).where(
                Security.asset_type.in_(_SCOPED_ASSET_TYPES)
            )
        ).all()
    }
    total_securities = session.scalar(sa.select(sa.func.count(Security.security_id))) or 0

    # Single pass over the year-partition files in the window. The
    # alternative — read_security() per id — opens millions of files
    # and runs for hours; this one finishes in ~30s.
    frame = _load_window_frame(storage, window_start, window_end)
    if frame.is_empty():
        return [], ScopeStats(
            n_total_securities=int(total_securities),
            n_passed_asset_type=len(asset_type_ids),
            n_passed_history=0,
            n_passed_basic_filter=0,
        )

    # Predicate 2: bar-count per security inside the window.
    counts = (
        frame.group_by("security_id")
        .agg(pl.len().alias("n_bars"))
        .filter(pl.col("n_bars") >= min_days)
    )
    history_ids: set[int] = {int(v) for v in counts["security_id"].to_list()}

    # Predicate 3: at least one date passes (close >= min_price) AND
    # (rolling-60-mean of dollar volume >= min_adv). Computed
    # vectorised per security_id using window functions.
    enriched = (
        frame.filter(pl.col("security_id").is_in(list(history_ids)))
        .sort(["security_id", "date"])
        .with_columns(
            (pl.col("adjusted_close") * pl.col("volume")).alias("dollar_volume"),
        )
        .with_columns(
            pl.col("dollar_volume")
            .rolling_mean(window_size=_ADV_WINDOW, min_samples=_ADV_WINDOW)
            .over("security_id")
            .alias("adv_60"),
        )
        .filter(
            (pl.col("adjusted_close") >= min_price) & (pl.col("adv_60") >= min_adv)
        )
    )
    basic_pass_ids: set[int] = {int(v) for v in enriched["security_id"].unique().to_list()}

    scoped = sorted(asset_type_ids & history_ids & basic_pass_ids)
    return scoped, ScopeStats(
        n_total_securities=int(total_securities),
        n_passed_asset_type=len(asset_type_ids),
        n_passed_history=len(asset_type_ids & history_ids),
        n_passed_basic_filter=len(scoped),
    )


def _load_window_frame(
    storage: PricesStorage,
    window_start: date,
    window_end: date,
) -> pl.DataFrame:
    """Read all bars in ``[window_start, window_end]`` across year files.

    Returns the columns we need for scope predicates — keeping the
    frame slim matters because we'll keep it in memory through the
    ``rolling_mean``.
    """
    prices_dir = storage._root / "prices_daily"
    if not prices_dir.exists():
        return pl.DataFrame(
            schema={
                "security_id": pl.Int64,
                "date": pl.Date,
                "adjusted_close": pl.Float64,
                "volume": pl.Int64,
            }
        )
    frames: list[pl.DataFrame] = []
    for year_dir in sorted(prices_dir.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.startswith("year="):
            continue
        try:
            year = int(year_dir.name.split("=", 1)[1])
        except ValueError:
            continue
        if year < window_start.year or year > window_end.year:
            continue
        file_path = year_dir / "prices.parquet"
        if not file_path.exists():
            continue
        yearly = pl.read_parquet(
            file_path,
            columns=["security_id", "date", "adjusted_close", "volume"],
        )
        yearly = yearly.filter(
            (pl.col("date") >= window_start) & (pl.col("date") <= window_end)
        )
        if yearly.height > 0:
            frames.append(yearly)
    if not frames:
        return pl.DataFrame()
    return pl.concat(frames, how="vertical").sort(["security_id", "date"])


# ----- identity collection -----------------------------------------------


def _gather_identities(
    session: Session,
    security_ids: Sequence[int],
) -> list[SecurityIdentifiers]:
    """For each in-scope security, gather current + historical tickers
    in one trip per side. Two queries total — fast for ~5k ids."""
    if not security_ids:
        return []

    ids = list(security_ids)
    securities = {
        row.security_id: row
        for row in session.execute(
            sa.select(Security).where(Security.security_id.in_(ids))
        ).scalars()
    }
    current_rows = session.execute(
        sa.select(SecurityTicker.security_id, SecurityTicker.ticker).where(
            SecurityTicker.security_id.in_(ids),
            SecurityTicker.valid_to.is_(None),
        )
    ).all()
    historical_rows = session.execute(
        sa.select(SecurityTicker.security_id, SecurityTicker.ticker).where(
            SecurityTicker.security_id.in_(ids),
            SecurityTicker.valid_to.isnot(None),
        )
    ).all()

    current_by_id: dict[int, list[str]] = {}
    for sid, ticker in current_rows:
        current_by_id.setdefault(int(sid), []).append(ticker)
    historical_by_id: dict[int, list[str]] = {}
    for sid, ticker in historical_rows:
        historical_by_id.setdefault(int(sid), []).append(ticker)

    out: list[SecurityIdentifiers] = []
    for sid in ids:
        sec = securities.get(sid)
        if sec is None:
            continue
        out.append(
            SecurityIdentifiers(
                security_id=sid,
                current_tickers=tuple(current_by_id.get(sid, [])),
                historical_tickers=tuple(historical_by_id.get(sid, [])),
                delisting_date=sec.delisting_date,
            )
        )
    return out


# ----- reporting + apply -------------------------------------------------


def _build_coverage_report(
    resolutions: Sequence[CikResolution],
    scope_stats: ScopeStats,
) -> dict[str, object]:
    by_source = Counter(r.source.value for r in resolutions)
    success_sources = (Source.OVERRIDE, Source.CURRENT_TICKER, Source.HISTORICAL_TICKER)
    n_resolved = sum(by_source.get(s.value, 0) for s in success_sources)
    n_scoped = len(resolutions)
    coverage_pct = (100.0 * n_resolved / n_scoped) if n_scoped else 0.0

    unresolved_samples: list[dict[str, object]] = []
    for r in resolutions:
        if r.cik is not None:
            continue
        if len(unresolved_samples) >= _UNRESOLVED_SAMPLE_CAP:
            break
        unresolved_samples.append(
            {
                "security_id": r.security_id,
                "source": r.source.value,
                "note": r.note,
            }
        )

    return {
        "scope": {
            "securities_total": scope_stats.n_total_securities,
            "passed_asset_type": scope_stats.n_passed_asset_type,
            "passed_history": scope_stats.n_passed_history,
            "passed_basic_filter": scope_stats.n_passed_basic_filter,
        },
        "resolutions": {
            "scoped": n_scoped,
            "resolved": n_resolved,
            "coverage_pct": round(coverage_pct, 2),
            "by_source": dict(by_source),
        },
        "unresolved_samples": unresolved_samples,
    }


def _apply_resolutions(session: Session, resolutions: Sequence[CikResolution]) -> int:
    """UPDATE ``securities.cik`` for every successfully-resolved row.

    Skips rows whose CIK is already set to the same value (idempotent
    re-runs). All updates run in the surrounding session's transaction,
    so an error mid-batch rolls back cleanly.
    """
    n_updated = 0
    for r in resolutions:
        if r.cik is None:
            continue
        cik_str = f"{r.cik:010d}"
        result = session.execute(
            sa.update(Security)
            .where(
                Security.security_id == r.security_id,
                sa.or_(Security.cik.is_(None), Security.cik != cik_str),
            )
            .values(cik=cik_str)
        )
        # SQLAlchemy 2.x: UPDATE returns CursorResult with .rowcount.
        n_updated += int(getattr(result, "rowcount", 0) or 0)
    return n_updated


# ----- CLI ---------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Resolve EODHD securities to SEC CIK numbers and (optionally) commit.",
    )
    parser.add_argument(
        "--window-start",
        type=date.fromisoformat,
        default=_DEFAULT_WINDOW_START,
        help="Scope filter: only consider securities with bars in [start, end].",
    )
    parser.add_argument(
        "--window-end",
        type=date.fromisoformat,
        default=_DEFAULT_WINDOW_END,
    )
    parser.add_argument(
        "--min-days",
        type=int,
        default=_DEFAULT_MIN_DAYS,
        help="Minimum number of trading bars inside the window to be in scope.",
    )
    parser.add_argument(
        "--min-price",
        type=float,
        default=_DEFAULT_MIN_PRICE,
        help="At least one date in window must satisfy adjusted_close >= this.",
    )
    parser.add_argument(
        "--min-adv",
        type=float,
        default=_DEFAULT_MIN_ADV,
        help="At least one date in window must satisfy ADV60 (USD) >= this.",
    )
    parser.add_argument(
        "--overrides-path",
        type=Path,
        default=Path("data") / "cik_overrides.csv",
    )
    parser.add_argument(
        "--refresh-sec",
        action="store_true",
        help="Bypass disk cache and re-fetch company_tickers_exchange.json.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit UPDATEs to securities.cik (default is dry-run / report-only).",
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
