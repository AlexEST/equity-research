"""Concrete :class:`UniverseDataAccess` adapter — Postgres + parquet.

Two implementations:

* :class:`UniverseDataReader` — per-security parquet reads at every
  ``list_candidates`` call. Simple; fine for SAMPLE_ROSTER scale.
* :class:`UniverseDataReaderPrefetched` — eagerly loads the price
  history it is given (close + dollar volume) into memory once, then
  answers each call with vectorized as-of lookups. Necessary at
  full-universe scale (~6-8k securities x N rebalances) where the
  per-security read pattern is O(N x M) parquet opens.

PIT cutoff: every input is taken at or before ``as_of - 1 day``
(t-1 close). This includes:

* The bar used as ``close_t_minus_1`` (largest bar with
  ``date < as_of``).
* The 60-day window for ADV (60 trading days ending at t-1).
* The latest EDGAR share count whose ``filing_date < as_of`` (see
  :mod:`equity_research.data.access.share_counts`).

``listing_first_bar`` is taken as the earliest bar in the security's
parquet history; it has no cutoff (it's a historical fact, not a
forward-looking signal).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import pandas as pd
import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.access.share_counts import latest_share_counts, load_share_counts
from equity_research.data.ingestion.eodhd.storage import PriceHistory, PriceScope, PricesStorage
from equity_research.data.storage.models import Security
from equity_research.universe.rules import UniverseCandidate, UniverseConfig

_ADV_WINDOW = 60  # trading days

# EODHD convention: ``close`` is the raw historical price, ``volume`` is
# back-adjusted to current-share equivalents, and ``adjusted_close`` is
# back-adjusted to "what one current share would be worth on that bar".
# So the economically-correct dollar volume on each bar is
# ``adjusted_close * volume`` — both in the same current-share frame.
# Mixing raw price with adjusted quantity over-states dollar volume by
# the cumulative split ratio (NVDA pre-2024-split: $647B/day under the
# wrong formula vs $64B/day actual). See docs/data-sources.md for the
# full convention table.
#
# A small number of reverse-split micro-caps ship with
# ``adjusted_close = 999_999.9999`` — a vendor placeholder for "we can't
# compute a clean adjustment". Bars whose ``adjusted_close / close``
# ratio exceeds this threshold are dropped from ADV: no realistic
# cumulative split factor over a 14-year window crosses 50x; anything
# above 1000x is unambiguously the sentinel.
_MAX_REASONABLE_ADJ_RATIO = 1000.0

# Dollar volume in current-share equivalents; sentinel bars have none.
_DOLLAR_VOLUME = pl.when(
    (pl.col("close") > 0.0)
    & (pl.col("adjusted_close") / pl.col("close") <= _MAX_REASONABLE_ADJ_RATIO)
).then(pl.col("adjusted_close") * pl.col("volume").cast(pl.Float64))

# Momentum looks back 365 days and low volatility 252 trading days.
_WARM_UP_YEARS = 2


def price_scope(session: Session, config: UniverseConfig, start: date) -> PriceScope:
    """The prices a backtest from ``start`` can use.

    With a market-cap floor only securities with a share count can ever
    enter the universe, about a quarter of those that have prices.
    """
    first_year = start.year - _WARM_UP_YEARS
    if config.min_market_cap <= 0:
        return PriceScope(first_year)
    counted = load_share_counts(session)["security_id"]
    return PriceScope(first_year, frozenset(int(security_id) for security_id in counted))


class UniverseDataReader:
    """Concrete :class:`UniverseDataAccess` backed by Postgres + parquet."""

    def __init__(self, session: Session, storage: PricesStorage) -> None:
        self._session = session
        self._storage = storage

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:
        cutoff = as_of - timedelta(days=1)
        securities = self._fetch_alive_securities(as_of)
        shares_map = latest_share_counts(load_share_counts(self._session), as_of)

        candidates: list[UniverseCandidate] = []
        for sec in securities:
            bars = self._storage.read_security(sec.security_id)
            close, adv = self._summarize_bars(bars, cutoff)
            first_bar = bars["date"][0] if not bars.is_empty() else None
            candidates.append(
                UniverseCandidate(
                    security_id=sec.security_id,
                    asset_type=sec.asset_type,
                    delisting_date=sec.delisting_date,
                    listing_first_bar=first_bar,
                    close_t_minus_1=close,
                    shares_outstanding=shares_map.get(sec.security_id),
                    adv_60d=adv,
                )
            )
        return candidates

    # ----- internals -----

    def _fetch_alive_securities(self, as_of: date) -> list[Security]:
        return list(
            self._session.scalars(
                sa.select(Security).where(
                    sa.or_(
                        Security.delisting_date.is_(None),
                        Security.delisting_date > as_of,
                    )
                )
            ).all()
        )

    def _summarize_bars(
        self,
        bars: pl.DataFrame,
        cutoff: date,
    ) -> tuple[float | None, float | None]:
        """Extract (close at t-1, ADV over the 60-day window ending t-1).

        ``close`` is the **raw** price at t-1 — that is what an investor
        would have paid on the bar, so the $5 price floor in the rule
        layer applies to this number rather than the back-adjusted one.

        ``adv`` is the mean of ``adjusted_close * volume`` over the
        trailing 60 bars, with vendor-sentinel bars filtered out. See
        the module-level note for the EODHD adjustment convention and
        why this formula is the correct one.
        """
        if bars.is_empty():
            return None, None
        before_cutoff = bars.filter(pl.col("date") <= cutoff).sort("date")
        if before_cutoff.is_empty():
            return None, None
        close = float(before_cutoff["close"][-1])
        window = before_cutoff.tail(_ADV_WINDOW)
        if window.height < _ADV_WINDOW:
            return close, None
        clean = window.filter(
            (pl.col("close") > 0.0)
            & (pl.col("adjusted_close") / pl.col("close") <= _MAX_REASONABLE_ADJ_RATIO)
        )
        if clean.height < _ADV_WINDOW:
            # Sentinel-driven exclusion left us with fewer than 60 usable
            # bars; refuse to compute a partial ADV rather than silently
            # under-state it.
            return close, None
        dollar_volumes: Iterable[float] = clean.with_columns(
            (pl.col("adjusted_close") * pl.col("volume").cast(pl.Float64)).alias("dv")
        )["dv"].to_list()
        adv = sum(dollar_volumes) / _ADV_WINDOW
        return close, adv


class UniverseDataReaderPrefetched:
    """Cache-backed :class:`UniverseDataAccess`.

    Loads the price history it is given once at construction into wide
    DataFrames (close, dollar volume) indexed by date with one column
    per ``security_id``. Each ``list_candidates`` call answers
    in O(N_securities) memory ops instead of O(N_securities x N_year_files)
    parquet opens.

    Memory: roughly 2 x ``n_securities x n_dates x 8`` bytes. The whole
    store (~6.7k cols x ~16k dates) takes 1.7 GB, and several times that
    while it is built; :func:`price_scope` gives the part a backtest needs.

    Same PIT cutoff semantics as :class:`UniverseDataReader`: every
    input is taken at or before ``as_of - 1 day``.
    """

    def __init__(self, session: Session, storage: PriceHistory) -> None:
        self._session = session
        # Raw close: the $5 floor is about what an investor would pay that day.
        self._close_panel = storage.panel(pl.col("close"))
        self._dv_panel = storage.panel(_DOLLAR_VOLUME)
        self._first_bar_map = storage.first_bar_dates()
        self._share_counts = load_share_counts(session)

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:
        cutoff = as_of - timedelta(days=1)
        ts_cutoff = pd.Timestamp(cutoff)
        securities = self._fetch_alive_securities(as_of)
        shares_map = latest_share_counts(self._share_counts, as_of)

        if self._close_panel.empty:
            return []

        cutoff_idx = self._close_panel.index.searchsorted(ts_cutoff, side="right") - 1
        if cutoff_idx < 0:
            return []

        # Forward-filled close at cutoff and ADV over the trailing 60 trading days
        # ending at cutoff. Compute once per call, then look up per security.
        close_window = self._close_panel.iloc[: cutoff_idx + 1]
        close_at_cutoff = close_window.ffill().iloc[-1]
        window_start = max(0, cutoff_idx + 1 - _ADV_WINDOW)
        dv_slice = self._dv_panel.iloc[window_start : cutoff_idx + 1]
        if len(dv_slice) >= _ADV_WINDOW:
            # ``mean`` skips NaN by default — exactly what we want for
            # the vendor-sentinel bars left out of ``_DOLLAR_VOLUME``.
            dollar_volume = dv_slice.mean()
        else:
            # Insufficient window; ADV undefined for this date.
            dollar_volume = pd.Series(dtype="float64")

        candidates: list[UniverseCandidate] = []
        for sec in securities:
            sid = sec.security_id
            close_val = close_at_cutoff.get(sid)
            close_t = (
                float(close_val)
                if close_val is not None and pd.notna(close_val)
                else None
            )
            adv_val = dollar_volume.get(sid) if not dollar_volume.empty else None
            adv_t = (
                float(adv_val)
                if adv_val is not None and pd.notna(adv_val)
                else None
            )
            candidates.append(
                UniverseCandidate(
                    security_id=sid,
                    asset_type=sec.asset_type,
                    delisting_date=sec.delisting_date,
                    listing_first_bar=self._first_bar_map.get(sid),
                    close_t_minus_1=close_t,
                    shares_outstanding=shares_map.get(sid),
                    adv_60d=adv_t,
                )
            )
        return candidates

    # ----- internals -----

    def _fetch_alive_securities(self, as_of: date) -> list[Security]:
        return list(
            self._session.scalars(
                sa.select(Security).where(
                    sa.or_(
                        Security.delisting_date.is_(None),
                        Security.delisting_date > as_of,
                    )
                )
            ).all()
        )


__all__ = ["UniverseDataReader", "UniverseDataReaderPrefetched", "price_scope"]
