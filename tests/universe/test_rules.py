"""Unit tests for :class:`UniverseBuilder` and :class:`UniverseConfig`.

Builder logic is pure in the supplied candidates, so these tests run
without Postgres or parquet by injecting a tiny in-memory
:class:`FakeUniverseDataAccess`. The DB-backed adapter is exercised
separately in ``test_data_access.py``.
"""

from __future__ import annotations

from datetime import date

from equity_research.universe.rules import (
    UniverseBuilder,
    UniverseCandidate,
    UniverseConfig,
)


class FakeUniverseDataAccess:
    """In-memory candidates keyed by ``as_of`` for hermetic tests."""

    def __init__(self, by_date: dict[date, list[UniverseCandidate]]) -> None:
        self._by_date = by_date

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:
        return list(self._by_date[as_of])


def _candidate(
    *,
    security_id: int = 1,
    asset_type: str = "common_stock",
    delisting_date: date | None = None,
    listing_first_bar: date | None = date(2010, 1, 1),
    close: float | None = 100.0,
    shares: float | None = 20_000_000.0,
    adv: float | None = 10_000_000.0,
) -> UniverseCandidate:
    return UniverseCandidate(
        security_id=security_id,
        asset_type=asset_type,
        delisting_date=delisting_date,
        listing_first_bar=listing_first_bar,
        close_t_minus_1=close,
        shares_outstanding=shares,
        adv_60d=adv,
    )


def _builder(
    candidates: list[UniverseCandidate],
    *,
    as_of: date = date(2024, 6, 3),
    config: UniverseConfig | None = None,
) -> UniverseBuilder:
    reader = FakeUniverseDataAccess({as_of: candidates})
    return UniverseBuilder(config=config or UniverseConfig(), data=reader)


# 1 -----------------------------------------------------------------------


def test_universe_excludes_microcaps() -> None:
    micro = _candidate(security_id=1, close=10.0, shares=20_000_000)  # mcap $200M
    big = _candidate(security_id=2, close=100.0, shares=15_000_000)  # mcap $1.5B
    builder = _builder([micro, big])
    members = builder.get_universe(date(2024, 6, 3))
    assert members == {2}


# 2 -----------------------------------------------------------------------


def test_universe_excludes_pennystocks() -> None:
    penny = _candidate(security_id=1, close=3.0, shares=500_000_000)
    big = _candidate(security_id=2, close=50.0, shares=30_000_000)
    builder = _builder([penny, big])
    members = builder.get_universe(date(2024, 6, 3))
    assert members == {2}


# 3 -----------------------------------------------------------------------


def test_universe_includes_delisted_at_active_dates() -> None:
    """Lehman: delisted Sep 2008, included on 2008-08-31."""
    lehman = _candidate(
        security_id=10,
        delisting_date=date(2008, 9, 15),
        close=20.0,
        shares=600_000_000,
        adv=500_000_000.0,
        listing_first_bar=date(2000, 1, 1),
    )
    builder = _builder([lehman], as_of=date(2008, 8, 31))
    assert builder.get_universe(date(2008, 8, 31)) == {10}


# 4 -----------------------------------------------------------------------


def test_universe_excludes_delisted_after_delisting() -> None:
    lehman = _candidate(
        security_id=10,
        delisting_date=date(2008, 9, 15),
        close=20.0,
        shares=600_000_000,
        adv=500_000_000.0,
        listing_first_bar=date(2000, 1, 1),
    )
    builder = _builder([lehman], as_of=date(2008, 9, 30))
    assert builder.get_universe(date(2008, 9, 30)) == set()


# 5 -----------------------------------------------------------------------


def test_buffer_band_smooths_transitions() -> None:
    """Russell-style buffer:

    * Without ``previous_universe``: strict top-N.
    * With ``previous_universe``: securities in the previous set are
      kept if their rank stays within ``N x (1 + buffer)``.
    """
    n = 10
    config = UniverseConfig(max_universe_size=n, buffer_band_pct=0.10)

    # 12 candidates, mcap-descending by security_id (1 = largest, 12 = smallest).
    cands = [
        _candidate(
            security_id=i,
            close=100.0,
            shares=15_000_000.0 + (12 - i) * 1_000_000.0,
            adv=10_000_000.0,
        )
        for i in range(1, 13)
    ]

    builder = _builder(cands, config=config)
    first = builder.get_universe(date(2024, 6, 3))
    assert first == set(range(1, 11))  # strict top-10

    # Now pretend the previous universe was {1..9, 11}. Even though 11 is
    # at rank 11, it must stay (within 10 * 1.10 = 11 buffer); 12 must not
    # enter (rank > 11).
    second = builder.get_universe(
        date(2024, 6, 3), previous_universe={1, 2, 3, 4, 5, 6, 7, 8, 9, 11}
    )
    assert 11 in second  # buffered: in previous and rank == 11 (index 10) < upper 11
    assert 12 not in second
    # All strict top-10 must also be in the result.
    assert set(range(1, 11)).issubset(second)


# 6 -----------------------------------------------------------------------


def test_no_lookahead_builder_is_pure_in_candidates() -> None:
    """The builder reads its inputs through ``data.list_candidates(as_of)``
    only — it must not consult the system clock or any other ambient
    state. Reproducibility on the same inputs is the load-bearing
    property the rest of the pipeline relies on.
    """
    cands = [_candidate(security_id=i) for i in range(1, 6)]
    builder = _builder(cands)
    first = builder.get_universe(date(2024, 6, 3))
    second = builder.get_universe(date(2024, 6, 3))
    assert first == second
    # Different as_of with the same candidate set should be a no-op as
    # well (the builder applies as_of only via the data adapter and via
    # the alive-on-as_of check).
    builder2 = _builder(cands, as_of=date(2030, 1, 1))
    third = builder2.get_universe(date(2030, 1, 1))
    assert third == first


# 7 -----------------------------------------------------------------------


def test_universe_size_reasonable_with_synthetic_distribution() -> None:
    """1500 candidates, ~20% deliberately fail the hard filter; with
    ``max_universe_size=1000`` the membership lands inside [800, 1200]
    on every sampled date in the synthetic 2015-2024 range."""
    rng_dates = [date(y, 6, 3) for y in range(2015, 2025)]

    def make_candidates(seed: int) -> list[UniverseCandidate]:
        cands: list[UniverseCandidate] = []
        for i in range(1, 1501):
            # Deterministic "noise": ~10% pennystocks, ~10% microcaps.
            if (i * 7 + seed) % 10 == 0:
                close = 2.0  # pennystock
                shares = 500_000_000.0
            elif (i * 11 + seed) % 10 == 1:
                close = 20.0
                shares = 10_000_000.0  # mcap $200M (microcap)
            else:
                close = 50.0
                shares = 20_000_000.0 + (1500 - i) * 1_000_000.0  # >= $1B
            cands.append(
                _candidate(
                    security_id=i,
                    close=close,
                    shares=shares,
                    adv=10_000_000.0,
                    listing_first_bar=date(2000, 1, 1),
                )
            )
        return cands

    config = UniverseConfig(max_universe_size=1000)
    by_date = {d: make_candidates(seed=i) for i, d in enumerate(rng_dates)}
    reader = FakeUniverseDataAccess(by_date)
    builder = UniverseBuilder(config=config, data=reader)

    sizes = [len(builder.get_universe(d)) for d in rng_dates]
    for s in sizes:
        assert 800 <= s <= 1200, f"out-of-range universe size: {s}; full series={sizes}"


# bonus -------------------------------------------------------------------


def test_listing_age_filter_rejects_recent_listings() -> None:
    """A security listed less than ``min_listing_days`` ago must drop."""
    fresh = _candidate(
        security_id=1,
        close=100.0,
        shares=50_000_000,
        listing_first_bar=date(2024, 1, 2),  # only ~150 days old as of 2024-06-03
    )
    seasoned = _candidate(
        security_id=2,
        close=100.0,
        shares=50_000_000,
        listing_first_bar=date(2010, 1, 1),
    )
    builder = _builder([fresh, seasoned])
    assert builder.get_universe(date(2024, 6, 3)) == {2}


def test_excluded_asset_types_drop() -> None:
    etf = _candidate(security_id=1, asset_type="etf")
    pref = _candidate(security_id=2, asset_type="preferred_stock")
    common = _candidate(security_id=3, asset_type="common_stock")
    builder = _builder([etf, pref, common])
    assert builder.get_universe(date(2024, 6, 3)) == {3}


def test_no_max_size_is_criteria_only() -> None:
    """When ``max_universe_size is None``, every passing candidate is kept."""
    cands = [_candidate(security_id=i, shares=20_000_000.0 + i * 500_000.0) for i in range(1, 51)]
    builder = _builder(cands, config=UniverseConfig(max_universe_size=None))
    assert builder.get_universe(date(2024, 6, 3)) == set(range(1, 51))
