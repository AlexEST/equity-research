"""Portfolio construction (step 5c-i).

Pure signal -> weights mapping. The backtester (5c-iii) calls
``construct(signal, as_of=...)`` once per rebalance date with a Series
of factor scores indexed by ``security_id`` and gets back a Series of
target weights. No turnover-aware logic, no vol targeting, no optimization
— equal-weight decile cuts are the MVP per user directive
2026-05-09; richer constructors land in Phase 2.
"""

from equity_research.portfolio.base import PortfolioConstructor
from equity_research.portfolio.decile import (
    DEFAULT_MIN_UNIVERSE_SIZE,
    CapWeightedLongOnlyDecile,
    LongOnlyDecile,
    LongShortDecile,
)

__all__ = [
    "DEFAULT_MIN_UNIVERSE_SIZE",
    "CapWeightedLongOnlyDecile",
    "LongOnlyDecile",
    "LongShortDecile",
    "PortfolioConstructor",
]
