"""Membership rules — UniverseConfig and UniverseBuilder.

The builder is the only public entry point for "given a point-in-time
data layer, what's the universe at ``as_of``?". It composes:

* a :class:`UniverseConfig` (the knobs)
* a :class:`UniverseDataAccess` adapter (the inputs)

and produces a ``set[int]`` of ``security_id`` values.

Hard filter (applied before any ranking):

* ``asset_type`` not in ``exclude_security_types`` (default excludes
  ETF, preferred, ADR, "other" — REITs are not separated from common
  stock in our schema and pass through)
* security is alive on ``as_of`` (``delisting_date is None`` or
  ``delisting_date > as_of``)
* ``listing_age`` (days from first /eod bar to ``as_of``) is at
  least ``min_listing_days`` AND at least 60 (we need 60 trading
  days to compute ADV; a shorter history would force a partial
  computation we deliberately refuse — see ADV note below)
* ``close`` at ``t-1`` >= ``min_price``
* ``market_cap = close x shares_outstanding`` >= ``min_market_cap``
  (shares come from the latest EDGAR ``shares_outstanding`` fact with
  ``filing_date <= as_of - 1 day``)
* 60-day average dollar volume >= ``min_adv_60d``

Optional sizing: if ``max_universe_size`` is set, the surviving
securities are ranked by market cap (descending) and truncated to the
top N, with an optional buffer band that lets last-period members
stay if they slip just past the cutoff (Russell-style).

Logging: every call emits one ``universe.constructed`` info event with
the membership size and aggregate market-cap stats. This is the canary
that catches universe-drift regressions in production.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from statistics import mean, median
from typing import Protocol

from equity_research.data.storage.models import AssetType
from equity_research.logging import get_logger

_log = get_logger(__name__)

DEFAULT_EXCLUDED_ASSET_TYPES: frozenset[str] = frozenset(
    {
        AssetType.etf.value,
        AssetType.preferred_stock.value,
        AssetType.adr.value,
        AssetType.other.value,
    }
)


@dataclass(frozen=True, slots=True)
class UniverseConfig:
    """Knobs that define the universe rule.

    Defaults are tuned for a Phase-1 large-cap research universe.
    """

    min_price: float = 5.0
    min_market_cap: float = 1_000_000_000.0  # $1B
    min_adv_60d: float = 5_000_000.0  # $5M average dollar volume over 60 days
    min_listing_days: int = 252
    max_universe_size: int | None = None  # criteria-only by default
    buffer_band_pct: float = 0.10  # only meaningful when max_universe_size is set
    exclude_security_types: frozenset[str] = field(
        default_factory=lambda: DEFAULT_EXCLUDED_ASSET_TYPES
    )


@dataclass(frozen=True, slots=True)
class UniverseCandidate:
    """All inputs the builder needs about one security at one ``as_of``.

    The :class:`UniverseDataAccess` adapter is responsible for filling
    these from Postgres + parquet at the PIT cutoff.
    """

    security_id: int
    asset_type: str
    delisting_date: date | None
    listing_first_bar: date | None
    close_t_minus_1: float | None
    shares_outstanding: float | None
    adv_60d: float | None

    def market_cap(self) -> float | None:
        if self.close_t_minus_1 is None or self.shares_outstanding is None:
            return None
        return self.close_t_minus_1 * self.shares_outstanding


class UniverseDataAccess(Protocol):
    """The data inputs the builder needs.

    The concrete production implementation is
    :class:`equity_research.universe.data_access.UniverseDataReader`;
    tests inject a deterministic in-memory implementation.
    """

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]: ...


class UniverseBuilder:
    """Apply the membership rules at one ``as_of`` date."""

    def __init__(self, *, config: UniverseConfig, data: UniverseDataAccess) -> None:
        self._config = config
        self._data = data

    def get_universe(
        self,
        as_of: date,
        previous_universe: set[int] | None = None,
    ) -> set[int]:
        candidates = self._data.list_candidates(as_of)
        passing = [c for c in candidates if self._passes_hard_filter(c, as_of)]
        ranked = sorted(
            passing,
            key=lambda c: c.market_cap() or 0.0,
            reverse=True,
        )

        if self._config.max_universe_size is None:
            members = {c.security_id for c in ranked}
        else:
            members = self._apply_buffer_band(ranked, previous_universe)

        self._log_summary(as_of, members, ranked)
        return members

    # ----- internals -----

    def _passes_hard_filter(  # noqa: PLR0911 — guard-clauses are clearer than a single boolean
        self, c: UniverseCandidate, as_of: date
    ) -> bool:
        cfg = self._config

        if c.asset_type in cfg.exclude_security_types:
            return False
        if c.delisting_date is not None and c.delisting_date <= as_of:
            return False
        if c.listing_first_bar is None:
            return False
        if (as_of - c.listing_first_bar).days < max(cfg.min_listing_days, 60):
            return False
        if c.close_t_minus_1 is None or c.close_t_minus_1 < cfg.min_price:
            return False
        # Market-cap floor is only enforced when configured > 0. With
        # ``min_market_cap == 0`` the filter is disabled entirely, so a
        # missing ``shares_outstanding`` (i.e. EDGAR fundamentals not
        # loaded) does not silently zero the universe out.
        if cfg.min_market_cap > 0:
            mcap = c.market_cap()
            if mcap is None or mcap < cfg.min_market_cap:
                return False
        return c.adv_60d is not None and c.adv_60d >= cfg.min_adv_60d

    def _apply_buffer_band(
        self,
        ranked: list[UniverseCandidate],
        previous_universe: set[int] | None,
    ) -> set[int]:
        """Top-N with an optional Russell-style buffer band.

        Without ``previous_universe``: take the top N strictly.
        With ``previous_universe``: take the top N, plus any
        previous member whose rank is within ``N x (1 + buffer)``.
        New (non-previous) entries require strict top-N.
        """
        n = self._config.max_universe_size
        assert n is not None  # guarded by caller
        upper = int(n * (1.0 + self._config.buffer_band_pct))

        if previous_universe is None:
            return {c.security_id for c in ranked[:n]}

        members: set[int] = set()
        for rank, c in enumerate(ranked):
            in_strict_top = rank < n
            in_buffer_band = rank < upper and c.security_id in previous_universe
            if in_strict_top or in_buffer_band:
                members.add(c.security_id)
        return members

    def _log_summary(
        self,
        as_of: date,
        members: set[int],
        ranked: list[UniverseCandidate],
    ) -> None:
        member_caps = [
            c.market_cap()
            for c in ranked
            if c.security_id in members and c.market_cap() is not None
        ]
        # mypy: filter above guarantees these are floats.
        non_null_caps: list[float] = [m for m in member_caps if m is not None]
        if non_null_caps:
            cap_mean = mean(non_null_caps)
            cap_median = median(non_null_caps)
        else:
            cap_mean = 0.0
            cap_median = 0.0
        _log.info(
            "universe.constructed",
            as_of=as_of.isoformat(),
            size=len(members),
            mean_mcap=cap_mean,
            median_mcap=cap_median,
            considered=len(ranked),
        )


__all__ = [
    "DEFAULT_EXCLUDED_ASSET_TYPES",
    "UniverseBuilder",
    "UniverseCandidate",
    "UniverseConfig",
    "UniverseDataAccess",
]
