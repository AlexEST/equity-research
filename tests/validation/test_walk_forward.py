"""Tests for the walk-forward fold layout and the runner.

The layout function is pure, so most checks are done in-process
without invoking the engine. The runner integration test plugs a
fake engine that records the windows it was called with.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
import pytest

from equity_research.backtester.results import BacktestResults
from equity_research.validation.walk_forward import (
    DEFAULT_WALK_FORWARD_CONFIG,
    WalkForwardConfig,
    WalkForwardFold,
    WalkForwardResults,
    WalkForwardRunner,
    generate_walk_forward_folds,
)

# ----- defaults ----------------------------------------------------------


def test_default_config_per_user_spec() -> None:
    cfg = DEFAULT_WALK_FORWARD_CONFIG
    assert cfg.n_folds == 5
    assert cfg.test_window_size_days == 252
    assert cfg.embargo_days == 21
    assert cfg.train_window_type == "expanding"
    assert cfg.train_window_size_days is None


# ----- expanding layout --------------------------------------------------


def test_expanding_layout_basic_geometry() -> None:
    """5 folds, 252-day test, 21-day embargo. Test windows tile the
    tail; train_start is the global start; train_end + embargo ==
    test_start for every fold."""
    cfg = WalkForwardConfig(
        n_folds=5,
        test_window_size_days=252,
        embargo_days=21,
        train_window_type="expanding",
    )
    start = date(2010, 1, 1)
    end = date(2024, 1, 1)
    folds = generate_walk_forward_folds(start=start, end=end, config=cfg)

    assert len(folds) == 5
    test_size = timedelta(days=252)
    embargo = timedelta(days=21)

    for i, fold in enumerate(folds):
        assert fold.fold_id == i
        # Train window grows from the global start.
        assert fold.train_start == start
        # Test windows tile the tail.
        expected_test_start = end - (5 - i) * test_size
        expected_test_end = end - (5 - i - 1) * test_size
        assert fold.test_start == expected_test_start
        assert fold.test_end == expected_test_end
        # Embargo separates train from test exactly.
        assert fold.train_end == fold.test_start - embargo
    # Final test ends at the global end.
    assert folds[-1].test_end == end


# ----- rolling layout ----------------------------------------------------


def test_rolling_layout_keeps_train_window_size_constant() -> None:
    cfg = WalkForwardConfig(
        n_folds=4,
        test_window_size_days=126,
        embargo_days=10,
        train_window_type="rolling",
        train_window_size_days=504,  # 2y train
    )
    folds = generate_walk_forward_folds(start=date(2015, 1, 1), end=date(2025, 1, 1), config=cfg)
    train_size = timedelta(days=504)
    embargo = timedelta(days=10)
    for fold in folds:
        # Train window is a *fixed* 504 days backwards from train_end.
        assert fold.train_end - fold.train_start == train_size
        # Embargo gap honoured.
        assert fold.test_start - fold.train_end == embargo


# ----- embargo & error cases --------------------------------------------


def test_zero_embargo_makes_train_end_equal_test_start() -> None:
    cfg = WalkForwardConfig(
        n_folds=3,
        test_window_size_days=100,
        embargo_days=0,
    )
    folds = generate_walk_forward_folds(start=date(2020, 1, 1), end=date(2024, 1, 1), config=cfg)
    for fold in folds:
        assert fold.train_end == fold.test_start


def test_insufficient_window_raises() -> None:
    cfg = WalkForwardConfig(n_folds=5, test_window_size_days=252)
    # Only ~3 years -> 5 x 252 = 1260 days won't fit.
    with pytest.raises(ValueError, match="not enough history"):
        generate_walk_forward_folds(start=date(2022, 1, 1), end=date(2025, 1, 1), config=cfg)


def test_rolling_requires_train_window_size_days() -> None:
    cfg = WalkForwardConfig(
        n_folds=3,
        test_window_size_days=100,
        train_window_type="rolling",
        train_window_size_days=None,
    )
    with pytest.raises(ValueError, match="train_window_size_days is required"):
        generate_walk_forward_folds(start=date(2010, 1, 1), end=date(2024, 1, 1), config=cfg)


def test_rolling_train_window_must_fit_inside_history() -> None:
    cfg = WalkForwardConfig(
        n_folds=3,
        test_window_size_days=100,
        embargo_days=10,
        train_window_type="rolling",
        train_window_size_days=10_000,  # absurdly large
    )
    with pytest.raises(ValueError, match="rolling train window starts before"):
        generate_walk_forward_folds(start=date(2010, 1, 1), end=date(2024, 1, 1), config=cfg)


def test_invalid_n_folds_raises() -> None:
    with pytest.raises(ValueError, match="n_folds must be >= 1"):
        generate_walk_forward_folds(
            start=date(2010, 1, 1),
            end=date(2024, 1, 1),
            config=WalkForwardConfig(n_folds=0),
        )


def test_invalid_test_window_size_raises() -> None:
    with pytest.raises(ValueError, match="test_window_size_days must be > 0"):
        generate_walk_forward_folds(
            start=date(2010, 1, 1),
            end=date(2024, 1, 1),
            config=WalkForwardConfig(n_folds=3, test_window_size_days=0),
        )


def test_negative_embargo_raises() -> None:
    with pytest.raises(ValueError, match="embargo_days must be >= 0"):
        generate_walk_forward_folds(
            start=date(2010, 1, 1),
            end=date(2024, 1, 1),
            config=WalkForwardConfig(n_folds=3, embargo_days=-1),
        )


# ----- runner integration ------------------------------------------------


@dataclass
class _FakeEngine:
    """Records calls and returns synthetic BacktestResults."""

    calls: list[tuple[date, date]]

    def run(
        self,
        *,
        start: date,
        end: date,
        initial_capital: float = 1_000_000.0,  # noqa: ARG002
    ) -> BacktestResults:
        self.calls.append((start, end))
        idx = pd.date_range(start, end, freq="D")
        gross = pd.Series(0.0, index=idx, dtype="float64", name="portfolio_return")
        return BacktestResults(
            daily_total_returns=gross,
            daily_gross_returns=gross,
            daily_excess_returns=gross.rename("excess_return"),
            daily_portfolio_value=pd.Series(
                1.0, index=idx, dtype="float64", name="portfolio_value"
            ),
        )


def test_runner_executes_engine_on_each_test_window() -> None:
    cfg = WalkForwardConfig(n_folds=3, test_window_size_days=252, embargo_days=21)
    fake = _FakeEngine(calls=[])
    runner = WalkForwardRunner(engine=fake, config=cfg)  # type: ignore[arg-type]
    results = runner.run(start=date(2018, 1, 1), end=date(2024, 1, 1), initial_capital=1_000_000.0)
    assert isinstance(results, WalkForwardResults)
    assert len(results.fold_results) == 3
    assert len(fake.calls) == 3
    # Each call is on the fold's test window, not the train window.
    for (start_arg, end_arg), fold in zip(fake.calls, results.folds, strict=True):
        assert start_arg == fold.test_start
        assert end_arg == fold.test_end


def test_aggregate_metrics_averages_across_folds() -> None:
    # Fold metadata is irrelevant for the aggregator; it only reads
    # the fold_results list.
    folds: list[WalkForwardFold] = []
    results = WalkForwardResults(
        folds=folds,
        fold_results=[
            BacktestResults(
                daily_total_returns=pd.Series([0.01, 0.02], dtype="float64"),
                daily_gross_returns=pd.Series([0.01, 0.02], dtype="float64"),
                daily_excess_returns=pd.Series([0.01, 0.02], dtype="float64"),
                daily_portfolio_value=pd.Series([1.01, 1.0302], dtype="float64"),
            ),
            BacktestResults(
                daily_total_returns=pd.Series([-0.01, 0.03], dtype="float64"),
                daily_gross_returns=pd.Series([-0.01, 0.03], dtype="float64"),
                daily_excess_returns=pd.Series([-0.01, 0.03], dtype="float64"),
                daily_portfolio_value=pd.Series([0.99, 1.0197], dtype="float64"),
            ),
        ],
    )
    agg = results.aggregate_metrics()
    assert "total_return_mean" in agg
    assert "sharpe_mean" in agg
    assert "max_drawdown_mean" in agg
    # Fold 0: total_return ~ 1.01*1.02 - 1 ~ 0.0302
    # Fold 1: total_return ~ 0.99*1.03 - 1 ~ 0.0197
    # mean ~ 0.025
    assert agg["total_return_mean"] == pytest.approx(((1.01 * 1.02 - 1) + (0.99 * 1.03 - 1)) / 2.0)


def test_empty_aggregate_does_not_crash() -> None:
    agg = WalkForwardResults(folds=[]).aggregate_metrics()
    for value in agg.values():
        assert value == 0.0
