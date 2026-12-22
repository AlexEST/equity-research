"""Market-capitalisation panel built from price + EDGAR shares.

Mcap on a given trading day = ``raw close * latest share count whose
filing_date precedes the day``. Both ingredients are already on disk —
adjusted close lives in the year-partitioned parquet, share counts live
in ``fundamentals_facts`` and are selected by
:mod:`equity_research.data.access.share_counts`. This module joins
them into a dense ``date * security_id -> mcap`` panel so downstream
consumers (e.g. the mcap-tiered cost model) get an O(1) lookup
without per-call queries.

Why ``close``, not ``adjusted_close``: market cap on a date is the
**number of current-equivalent shares times the price an investor
would pay that day**. EODHD's ``close`` is the raw historical price;
``volume`` is back-adjusted to current shares. The shares we get from
EDGAR are also current-share counts (XBRL reports the as-of-filing
share count, which already reflects splits up to that filing). So
``raw close * current-shares-at-the-filing`` is the right product —
the same convention the universe builder applies for the mcap-floor
filter (see ``src/equity_research/universe/rules.py``).

Shares filings happen quarterly (10-Q) or annually (10-K). Between
filings we **forward-fill** the share count, because that is what
the issuer told the public until the next filing.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import polars as pl
from sqlalchemy.orm import Session

from equity_research.data.access.share_counts import load_share_counts
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.logging import get_logger

_log = get_logger(__name__)



class MCapPanel:
    """Lookup-only ``(date, security_id) -> mcap`` panel.

    Build once at script startup; subsequent ``.lookup(as_of, ids)``
    calls are pure pandas indexing. Memory cost at top-1000 scale:
    ~10k dates x ~1500 cols x 8 bytes = ~120 MB; at full-universe
    scale it would be larger but the validators do not run there.
    """

    def __init__(self, panel: pd.DataFrame) -> None:
        self._panel = panel

    @property
    def is_empty(self) -> bool:
        return bool(self._panel.empty)

    def lookup(self, as_of: date, security_ids: list[int]) -> dict[int, float]:
        """Latest mcap on or before ``as_of`` for every requested id.

        Securities with no shares filing on or before ``as_of`` get
        dropped (the caller is expected to fall back to a flat-cost
        bucket for those). Securities that the panel has never heard
        of also drop silently.
        """
        if self._panel.empty:
            return {}
        ts = pd.Timestamp(as_of)
        idx = self._panel.index.searchsorted(ts, side="right") - 1
        if idx < 0:
            return {}
        row = self._panel.iloc[idx]
        out: dict[int, float] = {}
        for sid in security_ids:
            value = row.get(sid)
            if value is None or pd.isna(value):
                continue
            out[int(sid)] = float(value)
        return out

    @classmethod
    def build(
        cls,
        *,
        session: Session,
        storage: PricesStorage,
    ) -> MCapPanel:
        """Construct the panel from Postgres facts + parquet prices.

        Strategy:

        1. Load the share counts: ``security_id, filing_date, value``.
        2. Build a wide ``date x security_id`` raw-close panel from
           the year-partitioned parquet (reuses the same approach
           that ``UniverseDataReaderPrefetched`` uses).
        3. For each security that has facts, reindex its filings
           onto the date axis with ``method='ffill'`` so the latest
           pre-date filing is used.
        4. Element-wise multiply close x shares -> mcap panel.

        Caller is expected to keep a reference to the returned
        instance for the lifetime of the script run; rebuilding is
        not particularly expensive but is wasted work.
        """
        shares_long = load_share_counts(session)
        if shares_long.empty:
            _log.warning("mcap_panel.no_shares_facts")
            return cls(pd.DataFrame())
        close_panel = _build_close_panel(storage)
        if close_panel.empty:
            _log.warning("mcap_panel.no_prices_panel")
            return cls(pd.DataFrame())

        # For each security with shares filings, build a forward-filled
        # shares series aligned to the close_panel's date axis. Then
        # element-wise multiply.
        shares_by_id = (
            shares_long.set_index(["filing_date", "security_id"])["value"]
            .unstack("security_id")
            .sort_index()
        )
        # Reindex shares onto the close panel's index with forward-fill;
        # any security that has no filing before a given date stays NaN
        # there and naturally drops out of the mcap product.
        shares_aligned = shares_by_id.reindex(close_panel.index, method="ffill")
        # Restrict to columns present in both panels — securities with
        # filings but no price history (or vice versa) cannot have a
        # mcap series and are harmless to drop here.
        common_cols = close_panel.columns.intersection(shares_aligned.columns)
        if len(common_cols) == 0:
            _log.warning("mcap_panel.no_overlap")
            return cls(pd.DataFrame())
        mcap = (
            close_panel[common_cols].astype("float64")
            * shares_aligned[common_cols].astype("float64")
        ).sort_index()
        _log.info(
            "mcap_panel.built",
            n_dates=mcap.shape[0],
            n_securities=mcap.shape[1],
        )
        return cls(mcap)


def _build_close_panel(storage: PricesStorage) -> pd.DataFrame:
    """Same shape as :class:`UniverseDataReaderPrefetched._build_panels`
    but reads only the raw ``close`` column (mcap uses raw close)."""
    prices_dir = Path(storage._root) / "prices_daily"
    if not prices_dir.exists():
        return pd.DataFrame()
    frames: list[pd.DataFrame] = []
    for year_dir in sorted(prices_dir.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.startswith("year="):
            continue
        file_path = year_dir / "prices.parquet"
        if not file_path.exists():
            continue
        year_pl = pl.read_parquet(
            file_path,
            columns=["security_id", "date", "close"],
        )
        frames.append(year_pl.to_pandas())
    if not frames:
        return pd.DataFrame()
    long_df = pd.concat(frames, ignore_index=True)
    long_df["date"] = pd.to_datetime(long_df["date"])
    return long_df.pivot_table(
        index="date",
        columns="security_id",
        values="close",
        aggfunc="last",
    ).sort_index()


__all__ = ["MCapPanel"]
