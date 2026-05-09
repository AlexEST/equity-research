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

from equity_research.data.ingestion.eodhd.bulk_loader import (
    BulkLoadStats,
    DriftWarning,
    ingest_bulk_day,
)
from equity_research.data.ingestion.eodhd.client import EodhdClient, EodhdHTTPError
from equity_research.data.ingestion.eodhd.prices_loader import (
    PricesIngestionError,
    PricesIngestStats,
    ingest_prices_for_ticker,
)
from equity_research.data.ingestion.eodhd.sample_roster import SAMPLE_ROSTER, EodhdIssuer
from equity_research.data.ingestion.eodhd.sanity_edgar import SanityStats, run_edgar_sanity_check
from equity_research.data.ingestion.eodhd.schema import (
    Dividend,
    EodBar,
    ExchangeSymbol,
    Split,
)
from equity_research.data.ingestion.eodhd.storage import PRICES_SCHEMA, PricesStorage

__all__ = [
    "PRICES_SCHEMA",
    "SAMPLE_ROSTER",
    "BulkLoadStats",
    "Dividend",
    "DriftWarning",
    "EodBar",
    "EodhdClient",
    "EodhdHTTPError",
    "EodhdIssuer",
    "ExchangeSymbol",
    "PricesIngestStats",
    "PricesIngestionError",
    "PricesStorage",
    "SanityStats",
    "Split",
    "ingest_bulk_day",
    "ingest_prices_for_ticker",
    "run_edgar_sanity_check",
]
