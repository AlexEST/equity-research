"""Synthetic EODHD payloads modelled on the real probe captured in
``memory/reference_eodhd_api.md``. Used by client/parser/universe tests.
"""

from __future__ import annotations

from typing import Any


def exchange_symbols_us_active() -> list[dict[str, Any]]:
    """Realistic mix: NYSE common, NASDAQ common, NASDAQ preferred, plus
    rows that the universe filter must drop (PINK common, NYSE ETF, FUND)."""
    return [
        {
            "Code": "AAPL",
            "Name": "Apple Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": "US0378331005",
        },
        {
            "Code": "BAC.PK",
            "Name": "Bank of America Corp Preferred",
            "Country": "USA",
            "Exchange": "NYSE",
            "Currency": "USD",
            "Type": "Preferred Stock",
            "Isin": "US0605051046",
        },
        {
            "Code": "MSFT",
            "Name": "Microsoft Corporation",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": "US5949181045",
        },
        # ---- rows that must be filtered out ----
        {
            "Code": "SPY",
            "Name": "SPDR S&P 500 ETF Trust",
            "Country": "USA",
            "Exchange": "NYSE",
            "Currency": "USD",
            "Type": "ETF",
            "Isin": "US78462F1030",
        },
        {
            "Code": "GARBAGE",
            "Name": "Pink Sheet Junk",
            "Country": "USA",
            "Exchange": "PINK",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": None,
        },
        {
            "Code": "VTSAX",
            "Name": "Vanguard Total Stock Market Fund",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "FUND",
            "Isin": None,
        },
    ]


def exchange_symbols_us_delisted() -> list[dict[str, Any]]:
    """Three delisted issuers, all in scope."""
    return [
        {
            "Code": "FB",
            "Name": "Facebook Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": "US30303M1027",
        },
        {
            "Code": "FCAU",
            "Name": "Fiat Chrysler Automobiles N.V.",
            "Country": "USA",
            "Exchange": "NYSE",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": "NL0010877643",
        },
        {
            "Code": "DELL_OLD",
            "Name": "Dell Inc (pre-buyout)",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": None,
        },
    ]


def splits_aapl() -> list[dict[str, str]]:
    return [
        {"date": "1987-06-16", "split": "2.000000/1.000000"},
        {"date": "2000-06-21", "split": "2.000000/1.000000"},
        {"date": "2005-02-28", "split": "2.000000/1.000000"},
        {"date": "2014-06-09", "split": "7.000000/1.000000"},
        {"date": "2020-08-31", "split": "4.000000/1.000000"},
    ]


def dividends_aapl() -> list[dict[str, Any]]:
    return [
        {
            "date": "2020-02-07",
            "declarationDate": "2020-01-28",
            "recordDate": "2020-02-10",
            "paymentDate": "2020-02-13",
            "period": "Quarterly",
            "value": 0.1925,
            "unadjustedValue": 0.77,
            "currency": "USD",
        },
        {
            "date": "2020-05-08",
            "declarationDate": "2020-04-30",
            "recordDate": "2020-05-11",
            "paymentDate": "2020-05-14",
            "period": "Quarterly",
            "value": 0.205,
            "unadjustedValue": 0.82,
            "currency": "USD",
        },
        {
            # Older row with optional dates as the empty string sentinel
            # we've observed on EODHD.
            "date": "2012-08-09",
            "declarationDate": "",
            "recordDate": "0000-00-00",
            "paymentDate": "",
            "period": "Quarterly",
            "value": 0.379,
            "unadjustedValue": 2.65,
            "currency": "USD",
        },
    ]


def eod_aapl() -> list[dict[str, Any]]:
    return [
        {
            "date": "2026-04-01",
            "open": 254.08,
            "high": 256.18,
            "low": 253.33,
            "close": 255.63,
            "adjusted_close": 255.63,
            "volume": 40059400,
        },
        {
            "date": "2026-04-02",
            "open": 254.20,
            "high": 256.13,
            "low": 250.65,
            "close": 255.92,
            "adjusted_close": 255.92,
            "volume": 31289400,
        },
    ]
