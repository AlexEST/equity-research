"""Universe construction (step 5a).

Membership rules that, given a point-in-time data layer, produce the
set of ``security_id`` values that pass our research universe filter.

Public surface:

* :class:`UniverseConfig` — knobs (``min_price``, ``min_market_cap``,
  ``min_adv_60d``, ``min_listing_days``, ``max_universe_size``,
  ``buffer_band_pct``, ``exclude_security_types``).
* :class:`UniverseDataReader` — concrete adapter that backs the
  builder with ``securities`` + ``fundamentals_facts`` (Postgres) and
  ``prices_daily`` parquet.
* :class:`UniverseBuilder` — applies the rules; ``get_universe(as_of,
  previous_universe=None)`` returns the membership ``set[int]``.

The builder is point-in-time correct: every input is taken at or
before ``as_of - 1 day`` (i.e., t-1 close) so the membership decision
for ``as_of`` does not peek at intra-period information.
"""

from equity_research.universe.data_access import (
    UniverseDataReader,
    UniverseDataReaderPrefetched,
)
from equity_research.universe.rules import (
    DEFAULT_EXCLUDED_ASSET_TYPES,
    UniverseBuilder,
    UniverseConfig,
)

__all__ = [
    "DEFAULT_EXCLUDED_ASSET_TYPES",
    "UniverseBuilder",
    "UniverseConfig",
    "UniverseDataReader",
    "UniverseDataReaderPrefetched",
]
