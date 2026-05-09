"""Unit tests for the EODHD JSON-list → typed-model parsers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from equity_research.data.ingestion.eodhd.parser import (
    EodhdParseError,
    parse_dividends,
    parse_eod_bars,
    parse_exchange_symbols,
    parse_splits,
)

from .fixtures import dividends_aapl, eod_aapl, exchange_symbols_us_active, splits_aapl


def test_parse_exchange_symbols_full_roundtrip() -> None:
    parsed = parse_exchange_symbols(exchange_symbols_us_active())
    assert len(parsed) == 6
    aapl = next(s for s in parsed if s.code == "AAPL")
    assert aapl.exchange == "NASDAQ"
    assert aapl.type == "Common Stock"
    assert aapl.isin == "US0378331005"
    assert aapl.currency == "USD"
    # Pink-sheets row keeps Isin=None.
    junk = next(s for s in parsed if s.code == "GARBAGE")
    assert junk.isin is None


def test_parse_exchange_symbols_rejects_extra_fields() -> None:
    payload = [
        {
            "Code": "AAPL",
            "Name": "Apple Inc",
            "Country": "USA",
            "Exchange": "NASDAQ",
            "Currency": "USD",
            "Type": "Common Stock",
            "Isin": "US0378331005",
            "UnexpectedField": "should fail",
        }
    ]
    with pytest.raises(EodhdParseError) as exc:
        parse_exchange_symbols(payload)
    assert exc.value.kind == "exchange_symbol"
    assert exc.value.index == 0


def test_parse_splits_decomposes_ratio_string() -> None:
    parsed = parse_splits(splits_aapl())
    assert len(parsed) == 5
    aug_2020 = next(s for s in parsed if s.date == date(2020, 8, 31))
    assert aug_2020.ratio_to == Decimal("4.000000")
    assert aug_2020.ratio_from == Decimal("1.000000")


def test_parse_splits_rejects_malformed_ratio() -> None:
    with pytest.raises(EodhdParseError) as exc:
        parse_splits([{"date": "2020-01-01", "split": "no-slash-here"}])
    assert exc.value.kind == "split"
    assert exc.value.index == 0


def test_parse_dividends_coerces_empty_optional_dates() -> None:
    parsed = parse_dividends(dividends_aapl())
    assert len(parsed) == 3
    old_row = next(d for d in parsed if d.date == date(2012, 8, 9))
    # Both empty-string and "0000-00-00" should normalize to None.
    assert old_row.declaration_date is None
    assert old_row.record_date is None
    assert old_row.payment_date is None
    assert old_row.unadjusted_value == Decimal("2.65")


def test_parse_eod_bars_full_roundtrip() -> None:
    parsed = parse_eod_bars(eod_aapl())
    assert [b.date for b in parsed] == [date(2026, 4, 1), date(2026, 4, 2)]
    assert parsed[0].volume == 40059400
    assert parsed[0].adjusted_close == Decimal("255.63")
