"""JSON-list → typed-model parsers for EODHD payloads.

The client returns ``list[dict[str, Any]]``; these helpers validate and
coerce each row into the corresponding Pydantic model. Validation
errors include the row index so a single bad record in a multi-thousand
list is easy to locate.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from pydantic import ValidationError

from equity_research.data.ingestion.eodhd.schema import (
    BulkBar,
    Dividend,
    EodBar,
    ExchangeSymbol,
    Split,
)


class EodhdParseError(ValueError):
    """Raised when a payload row fails Pydantic validation.

    Carries the row index and the originating ValidationError so the
    caller can log it without re-walking the list.
    """

    def __init__(self, kind: str, index: int, original: ValidationError) -> None:
        super().__init__(f"failed to parse {kind} row {index}: {original}")
        self.kind = kind
        self.index = index
        self.original = original


def _parse_each(
    rows: Iterable[dict[str, Any]],
    kind: str,
    builder: Any,
) -> list[Any]:
    out: list[Any] = []
    for i, row in enumerate(rows):
        try:
            out.append(builder(row))
        except ValidationError as exc:
            raise EodhdParseError(kind, i, exc) from exc
    return out


def parse_exchange_symbols(rows: Iterable[dict[str, Any]]) -> list[ExchangeSymbol]:
    return _parse_each(rows, "exchange_symbol", ExchangeSymbol.model_validate)


def parse_eod_bars(rows: Iterable[dict[str, Any]]) -> list[EodBar]:
    return _parse_each(rows, "eod_bar", EodBar.model_validate)


def parse_bulk_bars(rows: Iterable[dict[str, Any]]) -> list[BulkBar]:
    return _parse_each(rows, "bulk_bar", BulkBar.model_validate)


def parse_dividends(rows: Iterable[dict[str, Any]]) -> list[Dividend]:
    return _parse_each(rows, "dividend", Dividend.model_validate)


def parse_splits(rows: Iterable[dict[str, Any]]) -> list[Split]:
    # Splits go through a custom factory because the wire format
    # ``"4.000000/1.000000"`` needs to be split before model construction.
    out: list[Split] = []
    for i, row in enumerate(rows):
        try:
            out.append(Split.from_wire(row))
        except (ValidationError, KeyError, ValueError) as exc:
            if isinstance(exc, ValidationError):
                raise EodhdParseError("split", i, exc) from exc
            raise EodhdParseError(
                "split",
                i,
                ValidationError.from_exception_data("Split", []),
            ) from exc
    return out


__all__ = [
    "EodhdParseError",
    "parse_bulk_bars",
    "parse_dividends",
    "parse_eod_bars",
    "parse_exchange_symbols",
    "parse_splits",
]
