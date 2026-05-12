"""SEC EDGAR fundamentals ingestion.

Public surface (the rest of the project should never import deeper):

* :class:`EdgarClient` — rate-limited HTTP client with on-disk JSON cache.
* :func:`parse_company_facts` — companyfacts JSON → normalized fact records.
* :class:`EdgarLoader` — persist parsed records into the bitemporal store.
* :data:`CORE_METRICS` — curated catalog of us-gaap concepts seeded into
  ``metric_definitions``.

Design notes:

* The companyfacts endpoint returns *every* us-gaap concept and *every*
  observation (incl. restatements) in one JSON blob per company. We hit it
  once per CIK, cache the response on disk, and parse offline. This is the
  only EDGAR endpoint we depend on for fundamentals.
* The submissions endpoint is hit once per CIK for the human-readable name,
  primary exchange, and current ticker. Historical ticker changes are not
  available from this source and are handled later (manual seed for now).
* SEC fair-access caps clients at 10 requests/second per IP. The default
  rate-limit setting in :mod:`equity_research.config` is 8 rps to leave
  headroom for retries.
"""

from __future__ import annotations

from .cik_resolver import (
    CikResolution,
    CikResolver,
    SecRegistry,
    SecurityIdentifiers,
    Source,
    fetch_sec_ticker_registry,
    load_overrides,
)
from .client import EdgarClient, EdgarHTTPError, RateLimiter
from .loader import EdgarLoader, IngestionStats
from .metrics import CORE_METRICS, CoreMetric
from .parser import ParsedFact, parse_company_facts, parse_submissions
from .sample_roster import SAMPLE_ROSTER, SampleIssuer

__all__ = [
    "CORE_METRICS",
    "SAMPLE_ROSTER",
    "CikResolution",
    "CikResolver",
    "CoreMetric",
    "EdgarClient",
    "EdgarHTTPError",
    "EdgarLoader",
    "IngestionStats",
    "ParsedFact",
    "RateLimiter",
    "SampleIssuer",
    "SecRegistry",
    "SecurityIdentifiers",
    "Source",
    "fetch_sec_ticker_registry",
    "load_overrides",
    "parse_company_facts",
    "parse_submissions",
]
