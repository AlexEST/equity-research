"""Market-capitalisation panel built from price + EDGAR shares.

Mcap on a given trading day = ``raw close * share count in force``.
Both ingredients are already on disk — the close lives in the
year-partitioned parquet, share counts live in ``fundamentals_facts``
and are selected by :mod:`equity_research.data.access.share_counts`.
This module joins them into a dense ``date * security_id -> mcap``
panel so downstream consumers (e.g. the mcap-tiered cost model) get an
O(1) lookup without per-call queries.

Why ``close``, not ``adjusted_close``: market cap on a date is the
**number of current-equivalent shares times the price an investor
would pay that day**. EODHD's ``close`` is the raw historical price;
``volume`` is back-adjusted to current shares. The counts we get from
EDGAR reflect splits up to the filing, and ``share_counts`` applies
the later ones on their day, so both factors are in that day's shares —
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
        """Market cap at the last close before ``as_of``, per requested id.

        Same convention as the universe rule: neither the close nor a
        filing of ``as_of`` itself is known yet. Securities without a
        share count by then are left out, as are ones the panel has
        never heard of; the caller decides what that means.
        """
        if self._panel.empty:
            return {}
        idx = self._panel.index.searchsorted(pd.Timestamp(as_of), side="left") - 1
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

        Caller is expected to keep a reference to the returned
        instance for the lifetime of the script run; rebuilding is
        not particularly expensive but is wasted work.
        """
        share_counts = load_share_counts(session)
        if share_counts.empty:
            _log.warning("mcap_panel.no_shares_facts")
            return cls(pd.DataFrame())
        close_panel = _build_close_panel(storage)
        if close_panel.empty:
            _log.warning("mcap_panel.no_prices_panel")
            return cls(pd.DataFrame())
        panel = cls.from_prices_and_counts(close_panel, share_counts)
        _log.info(
            "mcap_panel.built",
            n_dates=panel._panel.shape[0],
            n_securities=panel._panel.shape[1],
        )
        return panel

    @classmethod
    def from_prices_and_counts(cls, closes: pd.DataFrame, share_counts: pd.DataFrame) -> MCapPanel:
        """Multiply ``closes`` (date x security) by the counts in force.

        ``share_counts`` has ``security_id, known_on, value``. Securities
        change their counts on different days, so each column is carried
        forward on its own before the two tables are aligned.
        """
        counts_by_day = (
            share_counts.pivot(index="known_on", columns="security_id", values="value")
            .sort_index()
            .ffill()
        )
        in_force = counts_by_day.reindex(closes.index, method="ffill")
        priced_and_counted = closes.columns.intersection(in_force.columns)
        last_close = closes[priced_and_counted].astype("float64").ffill()
        return cls(last_close * in_force[priced_and_counted])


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
