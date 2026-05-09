"""Out-of-sample validation (step 5d).

Walk-forward only on this slice:

* :class:`WalkForwardConfig` — knobs.
* :class:`WalkForwardFold` — one (train, test) split.
* :func:`generate_walk_forward_folds` — pure layout function.
* :class:`WalkForwardRunner` — drives :class:`BacktestEngine`
  through every test window and bundles the per-fold
  :class:`BacktestResults` into a single :class:`WalkForwardResults`.

Purged k-fold and the Deflated Sharpe Ratio are deferred (see
``CLAUDE.md`` build order). They share this package's public surface
when they land.
"""

from equity_research.validation.walk_forward import (
    DEFAULT_WALK_FORWARD_CONFIG,
    WalkForwardConfig,
    WalkForwardFold,
    WalkForwardResults,
    WalkForwardRunner,
    generate_walk_forward_folds,
)

__all__ = [
    "DEFAULT_WALK_FORWARD_CONFIG",
    "WalkForwardConfig",
    "WalkForwardFold",
    "WalkForwardResults",
    "WalkForwardRunner",
    "generate_walk_forward_folds",
]
