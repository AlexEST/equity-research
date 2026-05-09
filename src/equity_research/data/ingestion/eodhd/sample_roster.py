"""Curated EODHD ticker roster for step-4b smoke runs.

Eight US issuers chosen to mirror the step-3 EDGAR sample. The overlap
is deliberate: ingesting the same names from both vendors lets us
exercise the ticker→security_id resolution logic on real survival
events (FB→META, FCAU→STLA, DELL re-IPO).

This is *only* a default for the CLI; users can pass ``--ticker`` to
override.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EodhdIssuer:
    ticker: str  # EODHD code, e.g. "AAPL", "BRK-B"
    exchange_group: str  # API path component, "US" for all of these
    primary_exchange: str  # value persisted to securities.primary_exchange
    note: str


SAMPLE_ROSTER: tuple[EodhdIssuer, ...] = (
    EodhdIssuer("AAPL", "US", "NASDAQ", "Apple Inc."),
    EodhdIssuer("MSFT", "US", "NASDAQ", "Microsoft Corp."),
    EodhdIssuer("GOOGL", "US", "NASDAQ", "Alphabet Class A"),
    EodhdIssuer("BRK-B", "US", "NYSE", "Berkshire Hathaway Class B"),
    EodhdIssuer("JPM", "US", "NYSE", "JPMorgan Chase"),
    EodhdIssuer("META", "US", "NASDAQ", "Meta Platforms (ex-FB)"),
    EodhdIssuer("STLA", "US", "NYSE", "Stellantis (ex-FCAU)"),
    EodhdIssuer("DELL", "US", "NYSE", "Dell Technologies (re-IPO)"),
)


__all__ = ["SAMPLE_ROSTER", "EodhdIssuer"]
