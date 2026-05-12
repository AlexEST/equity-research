"""Pick the subset of CIK-resolved securities that warrant an EDGAR backfill.

Selection rule (per user spec 2026-05-12):

* Already has ``securities.cik`` set (i.e., the resolver linked it).
* Median 60-day mean dollar volume over the **2020-2024** window is
  at least ``--min-median-adv`` (default $10M).
* Not delisted before 2020 — we want representative recent liquidity,
  not historical defunct large-caps.

The output is ``data/edgar_backfill_scope.csv`` (security_id, cik,
ticker, name, median_adv60_usd, rank). The CLI also prints the top-50
and bottom-50 by liquidity for a visual sanity check before the
operator kicks off the actual EDGAR backfill.

Rationale: instead of "exact top-1500 by mcap proxy", we backfill a
broader liquidity bucket (~2000 names). After EDGAR ingestion gives us
real ``shares_outstanding``, the universe rule picks the actual
top-N by mcap per rebalance date. This avoids a two-pass scope mistake
where the ADV-based pre-filter excludes a name the real mcap filter
would have kept.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.config import get_settings
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import Security, SecurityTicker
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)

_DEFAULT_WINDOW_START = date(2020, 1, 1)
_DEFAULT_WINDOW_END = date(2024, 12, 31)
_DEFAULT_MIN_MEDIAN_ADV = 10_000_000.0  # USD
_ADV_WINDOW_DAYS = 60
_TOP_N_PREVIEW = 50
# See docs/data-sources.md for the EODHD adjustment convention. Bars
# whose ``adjusted_close / close`` ratio exceeds this threshold are
# vendor-sentinel rows (``adjusted_close = 999_999.9999``) and get
# dropped from the ADV calculation.
_MAX_REASONABLE_ADJ_RATIO = 1000.0


@dataclass(frozen=True, slots=True)
class ScopeRow:
    security_id: int
    cik: str
    ticker: str
    name: str
    median_adv60_usd: float


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)

    _log.info(
        "select_backfill_scope.start",
        window=f"{args.window_start.isoformat()}..{args.window_end.isoformat()}",
        min_median_adv=args.min_median_adv,
        output=str(args.output),
    )

    median_adv = _compute_median_adv60(
        storage=storage,
        window_start=args.window_start,
        window_end=args.window_end,
    )
    _log.info(
        "select_backfill_scope.adv_computed",
        n_securities=len(median_adv),
    )

    with session_scope() as session:
        rows = _gather_resolved_rows(
            session=session,
            window_end=args.window_end,
            median_adv=median_adv,
            min_median_adv=args.min_median_adv,
        )

    rows.sort(key=lambda r: r.median_adv60_usd, reverse=True)
    _write_csv(rows, args.output)
    _print_preview(rows)
    print(f"\nWrote {len(rows)} rows to {args.output}", file=sys.stderr)
    return 0


# ----- ADV computation ---------------------------------------------------


def _compute_median_adv60(
    *,
    storage: PricesStorage,
    window_start: date,
    window_end: date,
) -> dict[int, float]:
    """Per-security median of the rolling 60-day mean dollar volume
    inside the window.

    Single pass over the year-partitioned parquet files; the rolling
    mean is computed per ``security_id`` via Polars window functions.
    Median over the per-date series is then a one-shot group-by. The
    whole operation finishes in ~30 seconds on the current ~6M-row
    panel.
    """
    prices_dir = storage._root / "prices_daily"
    if not prices_dir.exists():
        return {}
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
        frames.append(
            pl.read_parquet(
                file_path,
                columns=["security_id", "date", "close", "adjusted_close", "volume"],
            ).filter(
                (pl.col("date") >= window_start) & (pl.col("date") <= window_end)
            )
        )
    if not frames:
        return {}

    frame = pl.concat(frames).sort(["security_id", "date"])
    # EODHD convention: ``close`` is the raw historical close, ``volume``
    # is back-adjusted (current-share-equivalent), and ``adjusted_close``
    # is back-adjusted to "what one current share would be worth". The
    # economically-correct dollar volume on each bar is therefore
    # ``adjusted_close * volume`` — both in the same current-share frame.
    # ``close * volume`` mixes raw-price and adjusted-quantity and
    # over-states dollar volume by the cumulative split ratio (e.g.,
    # NVDA pre-2024-split jumps from $20B/day to $200B/day under that
    # mistaken formula).
    #
    # Sentinel filter: a small number of micro-caps that have undergone
    # repeated reverse splits ship with ``adjusted_close = 999,999.9999``
    # — a vendor placeholder for "we can't compute a clean adjustment".
    # Detect by the ratio ``adjusted_close / close``: real-world cumulative
    # split factors over our 2010-2024 window cap out at ~50x (NVDA's 4:1
    # in 2021 + 10:1 in 2024 = 40x); a ratio above 1000 is unambiguously
    # the vendor sentinel and we drop those bars from the ADV calc.
    enriched = (
        frame.filter(
            (pl.col("close") > 0)
            & (pl.col("adjusted_close") / pl.col("close") <= _MAX_REASONABLE_ADJ_RATIO)
        )
        .with_columns(
            (pl.col("adjusted_close") * pl.col("volume")).alias("dv"),
        )
        .with_columns(
            pl.col("dv")
            .rolling_mean(window_size=_ADV_WINDOW_DAYS, min_samples=_ADV_WINDOW_DAYS)
            .over("security_id")
            .alias("adv60"),
        )
        .filter(pl.col("adv60").is_not_null())
    )
    per_security = enriched.group_by("security_id").agg(
        pl.col("adv60").median().alias("median_adv60"),
    )
    return {
        int(r["security_id"]): float(r["median_adv60"])
        for r in per_security.to_dicts()
    }


# ----- DB join -----------------------------------------------------------


def _gather_resolved_rows(
    *,
    session: Session,
    window_end: date,
    median_adv: dict[int, float],
    min_median_adv: float,
) -> list[ScopeRow]:
    """Join CIK-resolved securities with the in-memory ADV map.

    The query filters in Postgres for CIK NOT NULL + not-delisted-
    before-window-start; the ADV threshold is applied in Python so
    we can carry the value through to the CSV output.
    """
    rows: list[ScopeRow] = []
    stmt = (
        sa.select(
            Security.security_id,
            Security.cik,
            Security.name,
            Security.delisting_date,
            SecurityTicker.ticker,
        )
        .join(
            SecurityTicker,
            sa.and_(
                Security.security_id == SecurityTicker.security_id,
                SecurityTicker.valid_to.is_(None),
            ),
        )
        .where(Security.cik.isnot(None))
    )
    for record in session.execute(stmt).all():
        sid = int(record.security_id)
        adv = median_adv.get(sid)
        if adv is None or adv < min_median_adv:
            continue
        if record.delisting_date is not None and record.delisting_date < window_end.replace(
            year=window_end.year - 4
        ):
            # "Not delisted before 2020" if window ends 2024-12-31.
            continue
        rows.append(
            ScopeRow(
                security_id=sid,
                cik=record.cik,
                ticker=record.ticker,
                name=record.name,
                median_adv60_usd=adv,
            )
        )
    return rows


# ----- output ------------------------------------------------------------


def _write_csv(rows: Sequence[ScopeRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write("rank,security_id,cik,ticker,name,median_adv60_usd\n")
        for rank, row in enumerate(rows, start=1):
            # Escape the name field defensively: vendor data has commas
            # and quotes peppered through.
            safe_name = row.name.replace('"', '""')
            fh.write(
                f'{rank},{row.security_id},{row.cik},{row.ticker},'
                f'"{safe_name}",{row.median_adv60_usd:.2f}\n'
            )


def _print_preview(rows: Sequence[ScopeRow]) -> None:
    if not rows:
        print("\n(no rows met the scope criteria)", file=sys.stderr)
        return

    print(f"\nTop {_TOP_N_PREVIEW} by median ADV60 (sanity check):")
    print(f"{'rank':>5}  {'ticker':<10} {'median_ADV60 ($M)':>20}  name")
    print("-" * 90)
    for rank, row in enumerate(rows[:_TOP_N_PREVIEW], start=1):
        print(
            f"{rank:>5}  {row.ticker:<10} {row.median_adv60_usd / 1e6:>18,.1f}M  "
            f"{row.name[:50]}"
        )

    n = len(rows)
    if n <= _TOP_N_PREVIEW:
        return
    print(f"\nBottom {_TOP_N_PREVIEW} by median ADV60 (sanity check):")
    print(f"{'rank':>5}  {'ticker':<10} {'median_ADV60 ($M)':>20}  name")
    print("-" * 90)
    for offset, row in enumerate(rows[-_TOP_N_PREVIEW:]):
        rank = n - _TOP_N_PREVIEW + offset + 1
        print(
            f"{rank:>5}  {row.ticker:<10} {row.median_adv60_usd / 1e6:>18,.1f}M  "
            f"{row.name[:50]}"
        )


# ----- CLI ---------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pick the subset of CIK-resolved securities to EDGAR-backfill.",
    )
    parser.add_argument(
        "--window-start",
        type=date.fromisoformat,
        default=_DEFAULT_WINDOW_START,
        help="ADV computation window start.",
    )
    parser.add_argument(
        "--window-end",
        type=date.fromisoformat,
        default=_DEFAULT_WINDOW_END,
    )
    parser.add_argument(
        "--min-median-adv",
        type=float,
        default=_DEFAULT_MIN_MEDIAN_ADV,
        help="Minimum median ADV60 (USD) inside the window to be in scope.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data") / "edgar_backfill_scope.csv",
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
