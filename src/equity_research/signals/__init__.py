"""Cross-sectional factor signals.

Each signal is a callable
``signal(as_of: date, universe: set[int]) -> pd.Series`` indexed by
``security_id`` with float scores. The backtester engine consumes
this exact signature.
"""

from equity_research.signals.low_vol import LowVol252, LowVol252Prefetched
from equity_research.signals.momentum import Momentum12_1, Momentum12_1Prefetched

__all__ = [
    "LowVol252",
    "LowVol252Prefetched",
    "Momentum12_1",
    "Momentum12_1Prefetched",
]
