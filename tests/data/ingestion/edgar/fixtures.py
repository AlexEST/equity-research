"""Fixture builders for EDGAR JSON payloads.

Hand-built so we can exercise specific shapes (restatements, missing
units, off-form filings, instant vs duration metrics) without depending
on the live SEC API. Returned dicts mirror the real endpoints exactly,
so the parser does not have a separate "test mode" branch.
"""

from __future__ import annotations

from typing import Any


def submissions_payload(
    *,
    cik: int = 9999999,
    name: str = "Test Issuer Inc.",
    tickers: tuple[str, ...] = ("TST",),
    exchanges: tuple[str, ...] = ("NASDAQ",),
) -> dict[str, Any]:
    """Minimal valid /submissions/CIK*.json shape."""
    return {
        "cik": cik,
        "name": name,
        "tickers": list(tickers),
        "exchanges": list(exchanges),
        "filings": {"recent": {}, "files": []},
    }


def companyfacts_payload(
    *,
    cik: int = 9999999,
    revenue_observations: list[dict[str, Any]] | None = None,
    assets_observations: list[dict[str, Any]] | None = None,
    extra_concepts: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Minimal /api/xbrl/companyfacts/CIK*.json with two optional concepts.

    ``revenue_observations`` is a duration metric (USD); ``assets_observations``
    is an instant metric (USD). Pass ``extra_concepts`` to inject additional
    concept payloads — each value is the full ``{"units": {...}}`` block
    already keyed by unit, so callers can mix in non-USD units to exercise
    the unit-mismatch branch.
    """
    revenue_observations = revenue_observations or _default_revenue_obs()
    assets_observations = assets_observations or _default_assets_obs()

    facts: dict[str, Any] = {
        "Revenues": {
            "label": "Revenues",
            "description": "Total revenue.",
            "units": {"USD": revenue_observations},
        },
        "Assets": {
            "label": "Assets",
            "description": "Total assets.",
            "units": {"USD": assets_observations},
        },
    }
    if extra_concepts:
        facts.update(extra_concepts)

    return {
        "cik": cik,
        "entityName": "Test Issuer Inc.",
        "facts": {"us-gaap": facts},
    }


def _default_revenue_obs() -> list[dict[str, Any]]:
    """Two duration-metric observations: an original 10-Q and a restated 10-K/A.

    Same period_end (2023-09-30) — different filing dates. The parser must
    keep both rows; the loader must mark the later one as a restatement.
    """
    return [
        {
            "start": "2023-07-01",
            "end": "2023-09-30",
            "val": 100000,
            "accn": "0009999999-23-000010",
            "fy": 2023,
            "fp": "Q3",
            "form": "10-Q",
            "filed": "2023-10-30",
        },
        {
            "start": "2023-07-01",
            "end": "2023-09-30",
            "val": 99500,
            "accn": "0009999999-24-000005",
            "fy": 2023,
            "fp": "Q3",
            "form": "10-K/A",
            "filed": "2024-03-15",
        },
        # An off-form 8-K that should be dropped by the parser.
        {
            "start": "2023-07-01",
            "end": "2023-09-30",
            "val": 99000,
            "accn": "0009999999-23-000099",
            "fy": 2023,
            "fp": "Q3",
            "form": "8-K",
            "filed": "2023-11-15",
        },
    ]


def _default_assets_obs() -> list[dict[str, Any]]:
    """One instant observation; no period_start."""
    return [
        {
            "end": "2023-09-30",
            "val": 5000000,
            "accn": "0009999999-23-000010",
            "fy": 2023,
            "fp": "Q3",
            "form": "10-Q",
            "filed": "2023-10-30",
        },
    ]
