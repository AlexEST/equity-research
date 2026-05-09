"""Concrete :class:`UniverseDataAccess` adapter — Postgres + parquet.

Pulls per-security inputs at one ``as_of`` date and assembles a list
of :class:`UniverseCandidate`. Designed for the SAMPLE_ROSTER scale
(<100 securities); for the full US universe (~6-8k issuers) the
per-security parquet read is the dominant cost and would benefit from
a cross-section pre-read of a single year file. That optimization is
deliberately deferred — the rule logic is correct at any scale and
the read pattern can be swapped without touching the rule code.

PIT cutoff: every input is taken at or before ``as_of - 1 day``
(t-1 close). This includes:

* The bar used as ``close_t_minus_1`` (largest bar with
  ``date < as_of``).
* The 60-day window for ADV (60 trading days ending at t-1).
* The latest EDGAR ``shares_outstanding`` fact whose
  ``filing_date < as_of``.

``listing_first_bar`` is taken as the earliest bar in the security's
parquet history; it has no cutoff (it's a historical fact, not a
forward-looking signal).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import polars as pl
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import (
    FundamentalsFact,
    MetricDefinition,
    Security,
)
from equity_research.universe.rules import UniverseCandidate

_SHARES_METRIC = "shares_outstanding"
_ADV_WINDOW = 60  # trading days


class UniverseDataReader:
    """Concrete :class:`UniverseDataAccess` backed by Postgres + parquet."""

    def __init__(self, session: Session, storage: PricesStorage) -> None:
        self._session = session
        self._storage = storage

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:
        cutoff = as_of - timedelta(days=1)
        securities = self._fetch_alive_securities(as_of)
        shares_map = self._fetch_pit_shares(as_of)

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

    def _fetch_pit_shares(self, as_of: date) -> dict[int, float]:
        """Latest ``shares_outstanding`` fact per security with
        ``filing_date < as_of``.

        Single SQL query; uses ``DISTINCT ON`` semantics expressed via
        a window-row-number subquery (portable enough across pg/sqlite
        even though our deploy is pg).
        """
        ranked = (
            sa.select(
                FundamentalsFact.security_id.label("security_id"),
                FundamentalsFact.value.label("value"),
                sa.func.row_number()
                .over(
                    partition_by=FundamentalsFact.security_id,
                    order_by=FundamentalsFact.filing_date.desc(),
                )
                .label("rn"),
            )
            .join(
                MetricDefinition,
                FundamentalsFact.metric_id == MetricDefinition.metric_id,
            )
            .where(MetricDefinition.name == _SHARES_METRIC)
            .where(FundamentalsFact.filing_date < as_of)
            .subquery()
        )
        rows = self._session.execute(
            sa.select(ranked.c.security_id, ranked.c.value).where(ranked.c.rn == 1)
        ).all()
        return {int(sid): float(value) for sid, value in rows}

    def _summarize_bars(
        self,
        bars: pl.DataFrame,
        cutoff: date,
    ) -> tuple[float | None, float | None]:
        """Extract (close at t-1, ADV over the 60-day window ending t-1)."""
        if bars.is_empty():
            return None, None
        before_cutoff = bars.filter(pl.col("date") <= cutoff).sort("date")
        if before_cutoff.is_empty():
            return None, None
        close = float(before_cutoff["close"][-1])
        window = before_cutoff.tail(_ADV_WINDOW)
        if window.height < _ADV_WINDOW:
            return close, None
        dollar_volumes: Iterable[float] = window.with_columns(
            (pl.col("close") * pl.col("volume").cast(pl.Float64)).alias("dv")
        )["dv"].to_list()
        adv = sum(dollar_volumes) / _ADV_WINDOW
        return close, adv


__all__ = ["UniverseDataReader"]
