"""Pure functions that turn EDGAR JSON payloads into normalized records.

No I/O, no DB. Inputs are :class:`dict` payloads as returned by
:class:`equity_research.data.ingestion.edgar.client.EdgarClient`; outputs
are dataclasses ready to be passed into the loader. Splitting parsing from
loading lets us:

* unit-test parsing against canned fixtures without a database;
* re-run parsing on cached JSON when the catalog grows or a bug is fixed,
  without re-hitting SEC.

What we keep and what we drop:

* Only the forms ``10-K``, ``10-Q``, ``10-K/A``, ``10-Q/A``, ``20-F`` and
  ``40-F`` are kept. 8-Ks occasionally republish facts but the dating is
  noisier; we accept the small loss of recall to keep the bitemporal
  invariants clean.
* Only concepts present in the curated catalog
  (:data:`metrics.CORE_METRICS_BY_CONCEPT`) are emitted. Other concepts
  are silently ignored — adding them is a catalog-only change. A catalog
  metric can also skip forms where its value would mislead.
* Only the unit declared on the catalog metric is consumed. If a fact's
  unit doesn't match (e.g. ``USD/shares`` vs the catalog's ``USD``), it
  is logged at WARNING and skipped.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from equity_research.logging import get_logger

from .metrics import CORE_METRICS_BY_CONCEPT, CoreMetric

_log = get_logger(__name__)

# Forms whose facts we trust. Everything else is dropped.
_KEPT_FORMS: frozenset[str] = frozenset(
    {"10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A"}
)

# `accession_number` column is `String(20)`; EDGAR accessions look like
# "0000320193-23-000106" which is exactly 20 chars. Older filings can be
# longer — defensively truncate rather than blow up the insert.
_ACCN_MAX_LEN = 20


@dataclass(frozen=True, slots=True)
class ParsedFact:
    """One normalized observation: ``(metric, period_end, filing_date, value)``.

    All fields map 1:1 onto :class:`equity_research.data.storage.models.FundamentalsFact`
    columns (modulo ``security_id``/``metric_id``, which the loader resolves).
    """

    metric_name: str
    period_end: date
    period_start: date | None
    fiscal_period: str | None
    filing_date: date
    accession_number: str | None
    value: Decimal


@dataclass(frozen=True, slots=True)
class ParsedSubmission:
    """The slice of ``/submissions/CIK{cik}.json`` we care about for the
    securities/tickers tables. Historical ticker changes are not in this
    payload — only the current set."""

    cik: int
    name: str
    current_tickers: tuple[str, ...]
    primary_exchange: str | None


def parse_submissions(payload: dict[str, Any]) -> ParsedSubmission:
    """Extract the security-level fields from a submissions payload.

    The submissions endpoint nests filings under ``payload['filings']``; we
    don't read that here — the companyfacts payload already carries the
    per-fact filing date we need for the bitemporal store.
    """
    cik_raw = payload.get("cik")
    if cik_raw is None:
        raise ValueError("submissions payload missing 'cik'")
    cik = int(cik_raw)

    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError(f"submissions payload for CIK {cik} missing 'name'")

    tickers_raw = payload.get("tickers") or []
    tickers = tuple(str(t).strip() for t in tickers_raw if str(t).strip())

    exchanges_raw = payload.get("exchanges") or []
    primary_exchange: str | None = None
    if exchanges_raw:
        primary_exchange = str(exchanges_raw[0]).strip() or None

    return ParsedSubmission(
        cik=cik,
        name=name,
        current_tickers=tickers,
        primary_exchange=primary_exchange,
    )


def parse_company_facts(payload: dict[str, Any]) -> Iterator[ParsedFact]:
    """Yield :class:`ParsedFact` for every observation matching the catalog.

    The companyfacts shape is::

        {"facts": {"<taxonomy>": {"<Concept>": {"units": {"<Unit>": [obs, ...]}}}}}

    where each ``obs`` is::

        {"start": "...", "end": "...", "val": ..., "accn": "...",
         "fy": ..., "fp": "...", "form": "...", "filed": "..."}

    The function is a generator so the caller can stream large payloads
    (Apple's full file is ~5 MB) without buffering all observations.
    """
    taxonomies = payload.get("facts") or {}
    for concept, metric in CORE_METRICS_BY_CONCEPT.items():
        taxonomy, name = concept.split(":", 1)
        concept_payload = (taxonomies.get(taxonomy) or {}).get(name)
        if concept_payload is None:
            continue

        units = concept_payload.get("units") or {}
        observations = units.get(metric.unit)
        if not observations:
            # The issuer reports this concept under a different unit, or not
            # at all. Logging at debug — common and uninteresting.
            _log.debug(
                "edgar.parser.unit_missing",
                concept=concept,
                expected_unit=metric.unit,
                available_units=list(units.keys()),
            )
            continue

        yield from _iter_observations(metric, observations)


def _iter_observations(
    metric: CoreMetric, observations: list[dict[str, Any]]
) -> Iterator[ParsedFact]:
    for obs in observations:
        form = str(obs.get("form") or "")
        if form not in _KEPT_FORMS or form in metric.skipped_forms:
            continue

        end_raw = obs.get("end")
        filed_raw = obs.get("filed")
        if not end_raw or not filed_raw:
            _log.warning(
                "edgar.parser.missing_dates",
                metric=metric.name,
                obs_keys=list(obs.keys()),
            )
            continue

        try:
            period_end = date.fromisoformat(end_raw)
            filing_date = date.fromisoformat(filed_raw)
        except ValueError as exc:
            _log.warning(
                "edgar.parser.bad_date",
                metric=metric.name,
                end=end_raw,
                filed=filed_raw,
                error=str(exc),
            )
            continue

        if filing_date < period_end:
            # ck_fund_facts_filing_after_period would reject this. EDGAR data
            # is generally clean, so log loudly: it's either bad source data
            # or a parser bug worth seeing.
            _log.warning(
                "edgar.parser.filing_before_period",
                metric=metric.name,
                period_end=period_end.isoformat(),
                filing_date=filing_date.isoformat(),
            )
            continue

        period_start = _parse_period_start(metric, obs, period_end)
        # ck_fund_facts_period_order requires period_start < period_end.
        if period_start is not None and period_start >= period_end:
            _log.warning(
                "edgar.parser.bad_period_range",
                metric=metric.name,
                period_start=period_start.isoformat(),
                period_end=period_end.isoformat(),
            )
            continue

        try:
            value = Decimal(str(obs["val"]))
        except (KeyError, TypeError, ValueError) as exc:
            _log.warning(
                "edgar.parser.bad_value",
                metric=metric.name,
                value=obs.get("val"),
                error=str(exc),
            )
            continue

        accn_raw = obs.get("accn")
        accession = str(accn_raw)[:_ACCN_MAX_LEN] if accn_raw else None

        fp_raw = obs.get("fp")
        fiscal_period = str(fp_raw)[:8] if fp_raw else None

        yield ParsedFact(
            metric_name=metric.name,
            period_end=period_end,
            period_start=period_start,
            fiscal_period=fiscal_period,
            filing_date=filing_date,
            accession_number=accession,
            value=value,
        )


def _parse_period_start(metric: CoreMetric, obs: dict[str, Any], period_end: date) -> date | None:
    """Return ``period_start`` for duration metrics, ``None`` for instants.

    EDGAR includes ``start`` on duration observations and omits it on
    instants, but a few issuers populate ``start = end`` on instants.
    Treat metric typing as authoritative.
    """
    if metric.period_type.value != "duration":
        return None
    start_raw = obs.get("start")
    if not start_raw:
        return None
    try:
        return date.fromisoformat(start_raw)
    except ValueError:
        _log.warning(
            "edgar.parser.bad_period_start",
            metric=metric.name,
            start=start_raw,
            period_end=period_end.isoformat(),
        )
        return None
