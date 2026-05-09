"""Walk-forward validation (step 5d).

Splits a date window ``[start, end]`` into ``n_folds`` consecutive
test slices, each preceded by a train slice and an embargo gap.

Layout (n_folds=4, expanding train):

    fold 0:  [start ........... train_end0][embargo][test 0]
    fold 1:  [start ............ train_end1][embargo][test 1]
    fold 2:  [start ............. train_end2][embargo][test 2]
    fold 3:  [start ............. train_end3][embargo][test 3]

Layout (n_folds=4, rolling train of fixed ``train_window_size_days``):

    fold 0:  [train_start0 -- train_end0][embargo][test 0]
    fold 1:               [train_start1 -- train_end1][embargo][test 1]
    fold 2:                            [train_start2 -- train_end2][embargo][test 2]
    fold 3:                                         [train_start3 -- train_end3][embargo][test 3]

Test slices are equal-sized (``test_window_size_days``) and tile the
**tail** of the window: ``test 0`` ends ``(n_folds - 1) *
test_window_size`` days before ``end`` and ``test n_folds-1`` ends at
``end``. The embargo gap (``embargo_days``) sits strictly between
``train_end`` and ``test_start``; it is the protection against signal
leakage from the train period into the test period via overlapping
holding windows or autocorrelated features.

Train phase is informational here. The current engine is signal-
agnostic and does not fit a model; the train window is recorded for
future ML signal-fitting work and for sanity assertions in tests.
The runner only **executes the engine on the test window** of each
fold.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean
from typing import Literal

from equity_research.backtester.engine import BacktestEngine
from equity_research.backtester.results import BacktestResults
from equity_research.logging import get_logger

_log = get_logger(__name__)

TrainWindowType = Literal["expanding", "rolling"]


@dataclass(frozen=True, slots=True)
class WalkForwardConfig:
    """Knobs for the walk-forward layout.

    Defaults (per user spec 2026-05-09): ``n_folds=5``,
    ``test_window_size_days=252`` (one calendar year),
    ``embargo_days=21`` (~one trading month).
    """

    n_folds: int = 5
    test_window_size_days: int = 252
    embargo_days: int = 21
    train_window_type: TrainWindowType = "expanding"
    # Required when ``train_window_type == "rolling"``. Ignored
    # for expanding (the train window grows from ``start``).
    train_window_size_days: int | None = None


DEFAULT_WALK_FORWARD_CONFIG = WalkForwardConfig()


@dataclass(frozen=True, slots=True)
class WalkForwardFold:
    """One (train, test) split with the embargo gap implicit between
    ``train_end`` and ``test_start``."""

    fold_id: int
    train_start: date
    train_end: date
    test_start: date
    test_end: date


@dataclass(frozen=True)
class WalkForwardResults:
    """Per-fold :class:`BacktestResults` plus convenience aggregates.

    The aggregate methods are intentionally simple averages — anything
    fancier (Diebold-Mariano, Deflated Sharpe) belongs in a separate
    statistics layer.
    """

    folds: list[WalkForwardFold]
    fold_results: list[BacktestResults] = field(default_factory=list)

    def aggregate_metrics(self) -> dict[str, float]:
        if not self.fold_results:
            return {
                "total_return_mean": 0.0,
                "annualized_return_mean": 0.0,
                "sharpe_mean": 0.0,
                "max_drawdown_mean": 0.0,
            }
        return {
            "total_return_mean": mean(r.total_return for r in self.fold_results),
            "annualized_return_mean": mean(r.annualized_return for r in self.fold_results),
            "sharpe_mean": mean(r.sharpe_ratio for r in self.fold_results),
            "max_drawdown_mean": mean(r.max_drawdown for r in self.fold_results),
        }


def generate_walk_forward_folds(
    *,
    start: date,
    end: date,
    config: WalkForwardConfig = DEFAULT_WALK_FORWARD_CONFIG,
) -> list[WalkForwardFold]:
    """Pure-functional fold layout. Raises ``ValueError`` on invalid
    inputs (insufficient history, missing rolling train size, etc).
    """
    if config.n_folds < 1:
        raise ValueError(f"n_folds must be >= 1, got {config.n_folds}")
    if config.test_window_size_days <= 0:
        raise ValueError(f"test_window_size_days must be > 0, got {config.test_window_size_days}")
    if config.embargo_days < 0:
        raise ValueError(f"embargo_days must be >= 0, got {config.embargo_days}")

    test_size = timedelta(days=config.test_window_size_days)
    embargo = timedelta(days=config.embargo_days)
    n = config.n_folds

    earliest_test_start = end - n * test_size
    if earliest_test_start <= start:
        raise ValueError(
            "not enough history for the requested layout: "
            f"need {n} x {config.test_window_size_days} = "
            f"{n * config.test_window_size_days} days of test on top of "
            f"a non-empty train, but the window {start} -> {end} only spans "
            f"{(end - start).days} days"
        )

    rolling_train_size: timedelta | None = None
    if config.train_window_type == "rolling":
        if config.train_window_size_days is None:
            raise ValueError("train_window_size_days is required when train_window_type='rolling'")
        if config.train_window_size_days <= 0:
            raise ValueError(
                f"train_window_size_days must be > 0, got {config.train_window_size_days}"
            )
        rolling_train_size = timedelta(days=config.train_window_size_days)

    folds: list[WalkForwardFold] = []
    for i in range(n):
        # Test windows tile the tail of [start, end]. test_start[i] is
        # earliest_test_start + i * test_size; test_end is one
        # test_size later (and the last fold's test_end equals end).
        test_start = end - (n - i) * test_size
        test_end = end - (n - i - 1) * test_size
        train_end = test_start - embargo

        if config.train_window_type == "expanding":
            train_start = start
        else:
            assert rolling_train_size is not None  # validated above
            train_start = train_end - rolling_train_size
            if train_start < start:
                raise ValueError(
                    f"fold {i} rolling train window starts before global "
                    f"start: {train_start} < {start}"
                )

        if train_end <= train_start:
            raise ValueError(
                f"fold {i} train window has non-positive length "
                f"({train_start} -> {train_end}); reduce embargo or n_folds"
            )

        folds.append(
            WalkForwardFold(
                fold_id=i,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
            )
        )

    _log.info(
        "validation.walk_forward.layout",
        n_folds=n,
        first_test_start=str(folds[0].test_start),
        last_test_end=str(folds[-1].test_end),
        train_type=config.train_window_type,
    )
    return folds


class WalkForwardRunner:
    """Drive a :class:`BacktestEngine` through each fold's test window.

    The train window is recorded on the fold for downstream
    consumers (signal-fitting code, tearsheet captions) but is not
    re-executed by the runner — the engine in 5c-iii-C is signal-
    agnostic and does no model fitting itself.
    """

    def __init__(
        self,
        *,
        engine: BacktestEngine,
        config: WalkForwardConfig = DEFAULT_WALK_FORWARD_CONFIG,
    ) -> None:
        self._engine = engine
        self._config = config

    def run(
        self,
        *,
        start: date,
        end: date,
        initial_capital: float = 1_000_000.0,
    ) -> WalkForwardResults:
        folds = generate_walk_forward_folds(start=start, end=end, config=self._config)
        fold_results = list(self._iter_fold_results(folds, initial_capital))
        return WalkForwardResults(folds=folds, fold_results=fold_results)

    def _iter_fold_results(
        self,
        folds: Iterable[WalkForwardFold],
        initial_capital: float,
    ) -> Iterable[BacktestResults]:
        for fold in folds:
            _log.info(
                "validation.walk_forward.fold_start",
                fold_id=fold.fold_id,
                test_start=str(fold.test_start),
                test_end=str(fold.test_end),
            )
            yield self._engine.run(
                start=fold.test_start,
                end=fold.test_end,
                initial_capital=initial_capital,
            )


__all__ = [
    "DEFAULT_WALK_FORWARD_CONFIG",
    "TrainWindowType",
    "WalkForwardConfig",
    "WalkForwardFold",
    "WalkForwardResults",
    "WalkForwardRunner",
    "generate_walk_forward_folds",
]
