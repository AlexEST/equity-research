"""EODHD ingestion package.

EODHD ("EOD Historical Data") is the primary vendor for prices,
corporate actions, and the survivorship-free universe in this project.
The fundamentals add-on is not part of the All World Extended plan;
fundamentals come from SEC EDGAR (see ``..edgar``).

Step 4 is delivered in three slices:

* **4a** — client + schema + universe loader (this slice).
* **4b** — per-ticker prices, splits, dividends, self-recomputed adj_close.
* **4c** — bulk daily updater + EDGAR-internal sanity checks.

See ``docs/data-sources.md`` for the vendor decision and endpoint catalog.
"""

from equity_research.data.ingestion.eodhd.client import EodhdClient, EodhdHTTPError
from equity_research.data.ingestion.eodhd.schema import (
    Dividend,
    EodBar,
    ExchangeSymbol,
    Split,
)

__all__ = [
    "Dividend",
    "EodBar",
    "EodhdClient",
    "EodhdHTTPError",
    "ExchangeSymbol",
    "Split",
]
