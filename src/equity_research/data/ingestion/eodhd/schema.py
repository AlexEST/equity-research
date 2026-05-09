"""Pydantic models mirroring EODHD response shapes.

The shapes here come from a real probe against the All World Extended
plan on 2026-05-09 (see ``memory/reference_eodhd_api.md``). They are
deliberately strict — extra fields are forbidden — so an upstream shape
change loudly fails the parser instead of being silently dropped.

All ISO date strings on the wire (``"YYYY-MM-DD"``) are coerced to
:class:`datetime.date`. Numeric fields are floats; pricing data carries
no more precision on the wire.
"""

from __future__ import annotations

from datetime import date as Date  # noqa: N812 — aliased to avoid shadowing pydantic field `date`
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Strict(BaseModel):
    """Common config: forbid extras so vendor schema drift fails loudly."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ExchangeSymbol(_Strict):
    """One row from ``GET /exchange-symbol-list/{EXCHANGE_GROUP}``.

    The granular ``Exchange`` (e.g. ``"NYSE"``, ``"NASDAQ"``, ``"PINK"``)
    is what we persist as ``securities.primary_exchange``; the request
    path uses the country-level group (e.g. ``"US"``).
    """

    code: str = Field(alias="Code")
    # Real-world rows ship nulls in just about every column for
    # legacy delisted issuers. Only ``code`` and ``exchange`` are
    # truly required (the universe filter needs them); everything
    # else falls back to None and gets dropped by the filter when
    # missing.
    name: str | None = Field(alias="Name", default=None)
    country: str | None = Field(alias="Country", default=None)
    exchange: str = Field(alias="Exchange")
    currency: str | None = Field(alias="Currency", default=None)
    type: str | None = Field(alias="Type", default=None)
    isin: str | None = Field(alias="Isin", default=None)


class Split(_Strict):
    """One row from ``GET /splits/{TICKER}.{EXCHANGE}``.

    The wire format ``"<numerator>/<denominator>"`` (e.g.
    ``"4.000000/1.000000"`` for a 4-for-1) is parsed into two decimals
    so downstream code can work with structured data instead of
    re-splitting strings.
    """

    date: Date
    ratio_to: Decimal
    ratio_from: Decimal

    @classmethod
    def from_wire(cls, payload: dict[str, str]) -> Split:
        ratio = payload["split"]
        if "/" not in ratio:
            raise ValueError(f"unexpected split ratio shape: {ratio!r}")
        num_str, denom_str = ratio.split("/", 1)
        return cls(
            date=Date.fromisoformat(payload["date"]),
            ratio_to=Decimal(num_str.strip()),
            ratio_from=Decimal(denom_str.strip()),
        )


class Dividend(_Strict):
    """One row from ``GET /div/{TICKER}.{EXCHANGE}``.

    ``value`` is split-adjusted (post all subsequent splits as of the
    pull date). ``unadjusted_value`` is the as-paid amount and is what
    we store as the canonical dividend amount in ``corporate_actions``.
    """

    date: Date
    declaration_date: Date | None = Field(alias="declarationDate", default=None)
    record_date: Date | None = Field(alias="recordDate", default=None)
    payment_date: Date | None = Field(alias="paymentDate", default=None)
    period: str | None = None
    value: Decimal
    unadjusted_value: Decimal = Field(alias="unadjustedValue")
    currency: str

    @field_validator("declaration_date", "record_date", "payment_date", mode="before")
    @classmethod
    def _coerce_optional_date(cls, v: object) -> object:
        # EODHD sometimes ships these as empty strings or "0000-00-00".
        if v in ("", "0000-00-00", None):
            return None
        return v


class EodBar(_Strict):
    """One row from ``GET /eod/{TICKER}.{EXCHANGE}``.

    ``adjusted_close`` is the vendor-side adjusted price; we keep it for
    cross-validation but recompute our own from raw OHLCV + corporate
    actions (see step 4b).
    """

    date: Date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    adjusted_close: Decimal
    volume: int


class BulkBar(_Strict):
    """One row from ``GET /eod-bulk-last-day/{EXCHANGE_GROUP}``.

    Self-contained: includes the symbol so we don't need a lookup
    parameter alongside the response.
    """

    code: str
    exchange_short_name: str
    date: Date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    adjusted_close: Decimal
    volume: int


__all__ = [
    "BulkBar",
    "Dividend",
    "EodBar",
    "ExchangeSymbol",
    "Split",
]
