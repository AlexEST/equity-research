"""Is one Sharpe ratio really higher than another?

Two strategies measured over the same days share most of their noise,
so their Sharpe ratios cannot be compared by looking at each one's own
error. :func:`bootstrap_sharpe_difference` resamples both series
together, in blocks of consecutive days so that volatility clustering
survives, and reports the 95% interval of the difference.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, sqrt

import numpy as np
import numpy.typing as npt
import pandas as pd

from equity_research.backtester.rates import TRADING_DAYS_PER_YEAR

_BLOCK_DAYS = 21
_DRAWS = 5000
_CI_95_PERCENTILES = (2.5, 97.5)

_Floats = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class SharpeDifference:
    """Annualised Sharpe of a strategy minus that of its benchmark."""

    difference: float
    ci_low: float
    ci_high: float


def bootstrap_sharpe_difference(
    excess: pd.Series, benchmark_excess: pd.Series, *, seed: int
) -> SharpeDifference:
    """Compare two daily excess-return series over the same days."""
    if not excess.index.equals(benchmark_excess.index):
        raise ValueError("both series must cover the same days")

    n_days = len(excess)
    n_blocks = ceil(n_days / _BLOCK_DAYS)
    block_starts = np.random.default_rng(seed).integers(0, n_days, size=(_DRAWS, n_blocks))

    def resampled(series: pd.Series) -> _Floats:
        return _sharpes_from_blocks(series.to_numpy(dtype="float64"), block_starts)

    draws = resampled(excess) - resampled(benchmark_excess)
    ci_low, ci_high = np.percentile(draws, _CI_95_PERCENTILES)
    return SharpeDifference(
        difference=_sharpe(excess) - _sharpe(benchmark_excess),
        ci_low=float(ci_low),
        ci_high=float(ci_high),
    )


def _sharpe(excess: pd.Series) -> float:
    return float(excess.mean() / excess.std(ddof=1) * sqrt(TRADING_DAYS_PER_YEAR))


def _sharpes_from_blocks(values: _Floats, block_starts: npt.NDArray[np.int64]) -> _Floats:
    """One Sharpe per row of ``block_starts``.

    A Sharpe needs only the sum and the sum of squares, so each block is
    summed once and the draws add up block sums. Blocks wrap around the
    end of the sample so every day is equally likely to be drawn.
    """
    wrapped = np.concatenate([values, values[: _BLOCK_DAYS - 1]])
    window = np.ones(_BLOCK_DAYS)
    block_sums = np.convolve(wrapped, window, mode="valid")
    block_square_sums = np.convolve(wrapped**2, window, mode="valid")

    n_drawn = block_starts.shape[1] * _BLOCK_DAYS
    mean = block_sums[block_starts].sum(axis=1) / n_drawn
    mean_square = block_square_sums[block_starts].sum(axis=1) / n_drawn
    variance = (mean_square - mean**2) * n_drawn / (n_drawn - 1)
    sharpes: _Floats = mean / np.sqrt(variance) * sqrt(TRADING_DAYS_PER_YEAR)
    return sharpes


__all__ = ["SharpeDifference", "bootstrap_sharpe_difference"]
