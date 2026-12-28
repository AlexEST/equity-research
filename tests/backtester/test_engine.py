"""End-to-end integration test for :class:`BacktestEngine`.

The engine itself is thin (each composed block has its own unit
tests in this directory and in ``tests/portfolio`` / ``tests/universe``);
this test just drives a synthetic 3-security run end-to-end and
checks that:

* the rebalance schedule is honoured;
* costs are computed and applied to the equity curve;
* the results dataclass comes out fully populated;
* metric properties don't crash on a real trajectory.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date
from pathlib import Path

import pandas as pd
import polars as pl
import pytest

from equity_research.backtester.costs import TransactionCostConfig, TransactionCostModel
from equity_research.backtester.engine import BacktestEngine, EngineDependencies
from equity_research.backtester.rates import FlatRateProvider
from equity_research.backtester.scheduling import BacktestConfig
from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage
from equity_research.portfolio.base import PortfolioConstructor
from equity_research.portfolio.decile import LongOnlyDecile
from equity_research.universe.rules import (
    UniverseBuilder,
    UniverseCandidate,
    UniverseConfig,
)

pytestmark = pytest.mark.integration


class _EqualWeightAll(PortfolioConstructor):
    """Test-only constructor that equal-weights every passing security.

    The default decile constructors cap the universe at 10% of
    members; with N=3 they would return an empty Series. We side-
    step that by going equal-weight across whatever the universe
    builder returns. Remembers the dates it was asked about.
    """

    def __init__(self) -> None:
        self.asked_as_of: list[date] = []

    @property
    def gross_exposure(self) -> float:
        return 1.0

    @property
    def net_exposure(self) -> float:
        return 1.0

    def construct(
        self,
        signal: pd.Series,
        *,
        as_of: date,
        held: Collection[int] = (),  # noqa: ARG002
    ) -> pd.Series:
        self.asked_as_of.append(as_of)
        clean = signal.dropna()
        if clean.empty:
            return pd.Series(dtype="float64")
        weight = 1.0 / len(clean)
        return pd.Series(weight, index=clean.index, dtype="float64")


class _FakeUniverseDataAccess:
    """Returns the same three securities every day."""

    def __init__(self, candidates: list[UniverseCandidate]) -> None:
        self._candidates = candidates

    def list_candidates(self, as_of: date) -> list[UniverseCandidate]:  # noqa: ARG002
        return list(self._candidates)


def _seed_history(
    storage: PricesStorage,
    *,
    security_id: int,
    ticker: str,
    bars: list[tuple[date, float]],
) -> None:
    if not bars:
        return
    frame = pl.DataFrame(
        {
            "security_id": [security_id] * len(bars),
            "ticker": [ticker] * len(bars),
            "date": [b[0] for b in bars],
            "open": [b[1] for b in bars],
            "high": [b[1] for b in bars],
            "low": [b[1] for b in bars],
            "close": [b[1] for b in bars],
            "volume": [1_000_000] * len(bars),
            "adjusted_close": [b[1] for b in bars],
        },
        schema=PRICES_SCHEMA,
    )
    storage.upsert_security(security_id=security_id, frame=frame)


def test_engine_runs_end_to_end_on_synthetic_data(tmp_path: Path) -> None:
    storage = PricesStorage(tmp_path / "parquet")

    # 200-day price path 2024-01-01 -> 2024-09 (covers Q1 + Q2 + Q3).
    # Linear growth pattern per security so the run produces
    # deterministic, non-trivial returns.
    business_days = pd.bdate_range("2024-01-01", "2024-09-30")
    paths = {
        1: [(d.date(), 100.0 + i * 0.10) for i, d in enumerate(business_days)],
        2: [(d.date(), 200.0 + i * 0.05) for i, d in enumerate(business_days)],
        3: [(d.date(), 50.0 + i * 0.20) for i, d in enumerate(business_days)],
    }
    for sid, bars in paths.items():
        _seed_history(storage, security_id=sid, ticker=f"S{sid}", bars=bars)

    candidates = [
        UniverseCandidate(
            security_id=sid,
            asset_type="common_stock",
            delisting_date=None,
            listing_first_bar=date(2010, 1, 1),
            close_t_minus_1=paths[sid][0][1],
            shares_outstanding=50_000_000.0,  # mcap >= $1B per row
            adv_60d=10_000_000.0,
        )
        for sid in [1, 2, 3]
    ]
    builder = UniverseBuilder(
        config=UniverseConfig(max_universe_size=None),
        data=_FakeUniverseDataAccess(candidates),
    )

    portfolio = _EqualWeightAll()
    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=portfolio,
        cost_model=TransactionCostModel(),
        rate_provider=FlatRateProvider(annual_rate=0.04),
        prices_storage=storage,
        signal_fn=lambda _d, universe: pd.Series({sid: float(sid) for sid in universe}),
    )

    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="quarterly"),
        deps=deps,
    )
    results = engine.run(
        start=date(2024, 1, 1),
        end=date(2024, 9, 30),
        initial_capital=1_000_000.0,
    )

    # Schedule: 3 quarter-end dates inside the window. Costs +
    # turnover recorded on each. The opening rebalance (cash -> full
    # exposure) always incurs the largest cost; later rebalances
    # carry a smaller-but-non-zero cost driven by the drift the
    # portfolio accumulated since the previous rebalance (engine
    # diffs against drifted weights, not raw target weights).
    assert portfolio.asked_as_of == [date(2024, 3, 28), date(2024, 6, 28), date(2024, 9, 30)]
    assert len(results.costs_per_rebalance) == 3
    assert len(results.turnover_per_rebalance) == 3
    assert results.costs_per_rebalance.iloc[0]["total"] > 0
    assert results.costs_per_rebalance.iloc[1]["total"] > 0
    assert results.costs_per_rebalance.iloc[2]["total"] > 0
    # Opening (cash -> full exposure) is the heaviest event:
    # 100% turnover vs sub-percent drift on subsequent rebalances.
    opening_cost = results.costs_per_rebalance.iloc[0]["total"]
    second_cost = results.costs_per_rebalance.iloc[1]["total"]
    assert opening_cost > second_cost

    # Equity curve and returns time series populated and aligned.
    assert not results.daily_portfolio_value.empty
    assert not results.daily_total_returns.empty
    assert not results.daily_excess_returns.empty
    assert len(results.daily_portfolio_value) == len(results.daily_total_returns)

    # Metrics computable without crashing; values are finite floats.
    summary = results.summary()
    assert "Total return" in summary
    assert "Sharpe ratio" in summary
    for value in (
        results.total_return,
        results.annualized_return,
        results.annualized_volatility,
        results.sharpe_ratio,
        results.max_drawdown,
    ):
        assert isinstance(value, float)
    # Linear-growth synthetic prices => positive total return.
    assert results.total_return > 0.0


def test_frictionless_single_stock_book_matches_buy_and_hold(tmp_path: Path) -> None:
    """Holding one stock at 100% and re-setting it to 100% every month
    is buy-and-hold. With zero frictions every daily return of the
    book must equal the stock's — rebalance days included, each
    counted once — and the curve must end at the stock's price ratio."""
    storage = PricesStorage(tmp_path / "parquet")
    business_days = pd.bdate_range("2024-01-01", "2024-06-28")
    # Uneven daily moves so a mis-booked rebalance day cannot cancel out.
    daily_moves = [0.01 if i % 3 == 0 else -0.004 for i in range(len(business_days))]
    path = (100.0 * (1.0 + pd.Series(daily_moves)).cumprod()).tolist()
    bars = [(d.date(), p) for d, p in zip(business_days, path, strict=True)]
    _seed_history(storage, security_id=1, ticker="S1", bars=bars)
    candidate = UniverseCandidate(
        security_id=1,
        asset_type="common_stock",
        delisting_date=None,
        listing_first_bar=date(2010, 1, 1),
        close_t_minus_1=100.0,
        shares_outstanding=50_000_000.0,
        adv_60d=10_000_000.0,
    )
    deps = EngineDependencies(
        universe_builder=UniverseBuilder(
            config=UniverseConfig(max_universe_size=None),
            data=_FakeUniverseDataAccess([candidate]),
        ),
        portfolio=_EqualWeightAll(),
        cost_model=TransactionCostModel(
            TransactionCostConfig(
                cost_bps_round_trip=0.0,
                short_borrow_bps_annual=0.0,
                commission_per_share=0.0,
                commission_minimum=0.0,
            )
        ),
        rate_provider=FlatRateProvider(annual_rate=0.0),
        prices_storage=storage,
        signal_fn=lambda _d, universe: pd.Series({sid: 1.0 for sid in universe}),
    )
    engine = BacktestEngine(config=BacktestConfig(rebalance_frequency="monthly"), deps=deps)

    results = engine.run(start=date(2024, 1, 1), end=date(2024, 6, 28), initial_capital=1e6)

    price = pd.Series({pd.Timestamp(d): p for d, p in bars})
    held = results.daily_total_returns.index
    stock_daily = price.pct_change().reindex(held).iloc[1:]
    buy_and_hold = price[held[-1]] / price[held[0]] - 1.0
    assert len(results.costs_per_rebalance) >= 5
    assert results.daily_total_returns.iloc[1:].to_numpy() == pytest.approx(
        stock_daily.to_numpy(), abs=1e-12
    )
    assert results.total_return == pytest.approx(buy_and_hold, rel=1e-9)
    assert results.daily_portfolio_value.iloc[-1] / 1e6 - 1.0 == pytest.approx(
        buy_and_hold, rel=1e-9
    )


def test_drifted_weights_drive_cost_on_unchanged_targets(tmp_path: Path) -> None:
    """When the constructor returns the **same** target weights at every
    rebalance, the cost model must still see a non-zero turnover —
    because the actual book has drifted between rebalances.

    Pre-fix behaviour was: ``prev_weights = target_weights`` after each
    rebalance, so the diff against the next (identical) target was
    always zero and spread cost was always zero on rebalance >=2.
    """
    storage = PricesStorage(tmp_path / "parquet")

    # Two securities with materially different per-day returns so the
    # equal-weight target drifts noticeably over each holding period.
    business_days = pd.bdate_range("2024-01-01", "2024-09-30")
    paths = {
        1: [(d.date(), 100.0 + i * 0.40) for i, d in enumerate(business_days)],  # +0.4/d
        2: [(d.date(), 100.0 - i * 0.10) for i, d in enumerate(business_days)],  # -0.1/d
    }
    for sid, bars in paths.items():
        _seed_history(storage, security_id=sid, ticker=f"S{sid}", bars=bars)

    candidates = [
        UniverseCandidate(
            security_id=sid,
            asset_type="common_stock",
            delisting_date=None,
            listing_first_bar=date(2010, 1, 1),
            close_t_minus_1=paths[sid][0][1],
            shares_outstanding=50_000_000.0,
            adv_60d=10_000_000.0,
        )
        for sid in [1, 2]
    ]
    builder = UniverseBuilder(
        config=UniverseConfig(max_universe_size=None),
        data=_FakeUniverseDataAccess(candidates),
    )
    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=_EqualWeightAll(),
        cost_model=TransactionCostModel(),
        rate_provider=FlatRateProvider(annual_rate=0.0),
        prices_storage=storage,
        # Constant signal: target stays at 50/50 every rebalance.
        signal_fn=lambda _d, universe: pd.Series({sid: 1.0 for sid in universe}),
    )
    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="quarterly"),
        deps=deps,
    )
    results = engine.run(
        start=date(2024, 1, 1),
        end=date(2024, 9, 30),
        initial_capital=1_000_000.0,
    )

    # Three rebalances: opening (full exposure from cash), then two
    # rebalances on identical targets where the cost is purely the
    # drift snap-back.
    assert len(results.costs_per_rebalance) == 3
    assert results.costs_per_rebalance.iloc[0]["total"] > 0
    # The two follow-up rebalances would each register zero cost under
    # the pre-fix bug. Today they're small but strictly positive
    # because the drift between rebalance dates produces a real trade.
    assert results.costs_per_rebalance.iloc[1]["spread_impact"] > 0.0
    assert results.costs_per_rebalance.iloc[2]["spread_impact"] > 0.0
    # Turnover series likewise: positive on every event.
    assert (results.turnover_per_rebalance > 0).all()


@pytest.mark.parametrize(
    ("hold_deciles", "expected_books"),
    [
        pytest.param(1, [{1, 2, 3, 4, 5}, {6, 7, 8, 9, 10}, {1, 2, 3, 4, 5}], id="no buffer"),
        pytest.param(2, [{1, 2, 3, 4, 5}, set(range(1, 11)), set(range(1, 11))], id="buffer"),
    ],
)
def test_the_constructor_learns_what_the_book_holds(
    tmp_path: Path, hold_deciles: int, expected_books: list[set[int]]
) -> None:
    """Names 1-5 and 6-10 swap the first and the second decile every
    month. Without a buffer the whole book is swapped with them; a
    two-decile hold range buys the newcomers and sells nobody."""
    storage = PricesStorage(tmp_path / "parquet")
    ids = range(1, 51)
    sessions = pd.bdate_range("2024-01-01", "2024-04-15")
    for sid in ids:
        bars = [(day.date(), 100.0) for day in sessions]
        _seed_history(storage, security_id=sid, ticker=f"S{sid}", bars=bars)
    candidates = [
        UniverseCandidate(
            security_id=sid,
            asset_type="common_stock",
            delisting_date=None,
            listing_first_bar=date(2010, 1, 1),
            close_t_minus_1=100.0,
            shares_outstanding=50_000_000.0,
            adv_60d=10_000_000.0,
        )
        for sid in ids
    ]

    def alternating_signal(as_of: date, universe: set[int]) -> pd.Series:
        ranks = pd.Series({sid: -float(sid) for sid in universe})
        if as_of.month % 2 == 0:
            ranks.loc[list(range(6, 11))] += 100.0
        return ranks

    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="monthly"),
        deps=EngineDependencies(
            universe_builder=UniverseBuilder(
                config=UniverseConfig(max_universe_size=None),
                data=_FakeUniverseDataAccess(candidates),
            ),
            portfolio=LongOnlyDecile(hold_deciles=hold_deciles),
            cost_model=TransactionCostModel(),
            rate_provider=FlatRateProvider(annual_rate=0.0),
            prices_storage=storage,
            signal_fn=alternating_signal,
        ),
    )

    results = engine.run(start=date(2024, 1, 1), end=date(2024, 4, 15))

    after_each_trade = results.weights_history[
        ~results.weights_history.index.duplicated(keep="last")
    ].loc[pd.to_datetime(results.turnover_per_rebalance.index)]
    books = [{int(sid) for sid in row[row > 0].index} for _, row in after_each_trade.iterrows()]
    assert books == expected_books


def test_engine_returns_empty_results_for_empty_window(tmp_path: Path) -> None:
    """A window with no rebalance dates -> empty results dataclass."""
    storage = PricesStorage(tmp_path / "parquet")
    builder = UniverseBuilder(
        config=UniverseConfig(),
        data=_FakeUniverseDataAccess([]),
    )
    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=_EqualWeightAll(),
        cost_model=TransactionCostModel(),
        rate_provider=FlatRateProvider(0.0),
        prices_storage=storage,
        signal_fn=lambda _d, _u: pd.Series(dtype="float64"),
    )
    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="monthly"),
        deps=deps,
    )
    # A weekend-only window has zero trading days -> zero rebalance dates.
    results = engine.run(
        start=date(2024, 1, 6),
        end=date(2024, 1, 7),
        initial_capital=1_000_000.0,
    )
    assert results.daily_portfolio_value.empty
    assert results.total_return == 0.0


class _FixedWeights(PortfolioConstructor):
    """Test-only constructor that returns the same book every rebalance."""

    def __init__(self, weights: dict[int, float]) -> None:
        self._weights = pd.Series(weights, dtype="float64")

    @property
    def gross_exposure(self) -> float:
        return float(self._weights.abs().sum())

    @property
    def net_exposure(self) -> float:
        return float(self._weights.sum())

    def construct(
        self,
        signal: pd.Series,  # noqa: ARG002
        *,
        as_of: date,  # noqa: ARG002
        held: Collection[int] = (),  # noqa: ARG002
    ) -> pd.Series:
        return self._weights.copy()


_RF_ANNUAL = 0.04


@pytest.mark.parametrize(
    ("book", "expected_daily_return"),
    [
        # Dollar-neutral: the capital sits as collateral and earns RF.
        ({1: 0.5, 2: -0.5}, _RF_ANNUAL / 252.0),
        # Fully invested: no idle cash, flat prices -> nothing earned.
        ({1: 0.5, 2: 0.5}, 0.0),
    ],
)
def test_uninvested_capital_earns_the_risk_free_rate(
    tmp_path: Path, book: dict[int, float], expected_daily_return: float
) -> None:
    """With flat prices and zero frictions, a book earns exactly the
    risk-free rate on the capital it does not hold in stocks. A
    dollar-neutral long-short therefore has ~zero excess return
    instead of losing RF every day."""
    storage = PricesStorage(tmp_path / "parquet")
    business_days = pd.bdate_range("2024-01-01", "2024-06-28")
    for sid in (1, 2):
        _seed_history(
            storage,
            security_id=sid,
            ticker=f"S{sid}",
            bars=[(d.date(), 100.0) for d in business_days],
        )
    candidates = [
        UniverseCandidate(
            security_id=sid,
            asset_type="common_stock",
            delisting_date=None,
            listing_first_bar=date(2010, 1, 1),
            close_t_minus_1=100.0,
            shares_outstanding=50_000_000.0,
            adv_60d=10_000_000.0,
        )
        for sid in (1, 2)
    ]
    frictionless = TransactionCostModel(
        TransactionCostConfig(
            cost_bps_round_trip=0.0,
            short_borrow_bps_annual=0.0,
            commission_per_share=0.0,
            commission_minimum=0.0,
        )
    )
    deps = EngineDependencies(
        universe_builder=UniverseBuilder(
            config=UniverseConfig(max_universe_size=None),
            data=_FakeUniverseDataAccess(candidates),
        ),
        portfolio=_FixedWeights(book),
        cost_model=frictionless,
        rate_provider=FlatRateProvider(annual_rate=_RF_ANNUAL),
        prices_storage=storage,
        signal_fn=lambda _d, universe: pd.Series({sid: 1.0 for sid in universe}),
    )
    engine = BacktestEngine(config=BacktestConfig(rebalance_frequency="monthly"), deps=deps)

    results = engine.run(start=date(2024, 1, 1), end=date(2024, 6, 28), initial_capital=1e6)

    held_days = results.daily_total_returns.iloc[1:]
    assert len(held_days) > 50
    assert held_days.to_numpy() == pytest.approx(expected_daily_return, abs=1e-12)
