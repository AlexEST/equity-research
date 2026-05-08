"""Hand-curated CIK list for step-3 ingestion exercises.

Eight issuers chosen to stress different parts of the pipeline:

* AAPL, MSFT, GOOGL — large-cap, deep filing history, long restatement chains.
* BRK-B — non-standard reporting cadence, very large balance sheet,
  Berkshire Hathaway issues equity in two share classes.
* JPM — financials sector (different concept usage from non-financials).
* META — formerly FB; tests the *current ticker* surfaced from EDGAR
  even though we'll backfill historical FB tickers in a later step.
* STLA — formerly FCAU; tests cross-listing (NYSE + Borsa Italiana) and
  a name-change/merger event (FCA + PSA → Stellantis, 2021-01-16).
* DELL — has been take-private and re-IPO'd; non-monotonic filing
  history is a useful corner case for the bitemporal ordering.

This list is *only* a default for the CLI; users can pass ``--cik`` to
override. It is not a Russell-N proxy and should not be used as one.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SampleIssuer:
    cik: int
    note: str


SAMPLE_ROSTER: tuple[SampleIssuer, ...] = (
    SampleIssuer(cik=320193, note="Apple Inc. (AAPL)"),
    SampleIssuer(cik=789019, note="Microsoft Corp. (MSFT)"),
    SampleIssuer(cik=1652044, note="Alphabet Inc. (GOOGL/GOOG)"),
    SampleIssuer(cik=1067983, note="Berkshire Hathaway Inc. (BRK-A/BRK-B)"),
    SampleIssuer(cik=19617, note="JPMorgan Chase & Co. (JPM) — financials"),
    SampleIssuer(cik=1326801, note="Meta Platforms Inc. (META, ex-FB)"),
    SampleIssuer(cik=1605484, note="Stellantis N.V. (STLA, ex-FCAU)"),
    SampleIssuer(cik=1571996, note="Dell Technologies Inc. (DELL) — re-IPO"),
)


__all__ = ["SAMPLE_ROSTER", "SampleIssuer"]
