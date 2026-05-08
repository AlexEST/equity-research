"""Curated catalog of fundamental metrics seeded into ``metric_definitions``.

A "core-15" cut covering the inputs needed for the canonical value, quality,
and profitability factors. Future steps add to this list rather than rebuild
it; the seed migration is idempotent (``ON CONFLICT (name) DO NOTHING``) so
re-running is safe.

Why these specific concepts:

* Income statement: ``Revenues``, ``GrossProfit``, ``OperatingIncomeLoss``,
  ``NetIncomeLoss``, ``ResearchAndDevelopmentExpense``, ``EarningsPerShareBasic``,
  ``EarningsPerShareDiluted``.
* Balance sheet: ``Assets``, ``Liabilities``, ``StockholdersEquity``,
  ``CashAndCashEquivalentsAtCarryingValue``, ``LongTermDebt``,
  ``CommonStockSharesOutstanding``.
* Cash flow: ``NetCashProvidedByUsedInOperatingActivities``,
  ``PaymentsToAcquirePropertyPlantAndEquipment`` (capex proxy).

Concept names are case-sensitive and must match SEC's us-gaap taxonomy
literally — that is what EDGAR's company-facts JSON keys on. Some issuers
use ``RevenueFromContractWithCustomerExcludingAssessedTax`` instead of
``Revenues``; that is left for a follow-up "metric aliasing" pass and is
not handled here.
"""

from __future__ import annotations

from dataclasses import dataclass

from equity_research.data.storage.models import PeriodType, Statement


@dataclass(frozen=True, slots=True)
class CoreMetric:
    """A row in the metric catalog as it ships with the seed migration."""

    name: str
    """Canonical short name. Used as the public key for callers and
    for the unique constraint in ``metric_definitions.name``."""

    source_concept: str
    """SEC us-gaap concept (e.g. ``us-gaap:Revenues``). The ``us-gaap:``
    prefix is stripped when querying companyfacts, but stored verbatim
    here for provenance."""

    period_type: PeriodType
    """``instant`` for stock variables (balance-sheet items, share count);
    ``duration`` for flow variables (revenue, EPS-over-period)."""

    statement: Statement
    """Used for grouped queries (eg. "all income-statement items as of X")."""

    unit: str
    """EDGAR unit token: ``USD``, ``shares``, ``USD/shares``. Matched
    against the unit key in companyfacts; mismatches are logged and skipped."""

    description: str


# Order matches the docstring grouping above; the seed migration inserts in
# this order so primary keys are stable across machines (helpful when
# eyeballing fact rows by metric_id during dev).
CORE_METRICS: tuple[CoreMetric, ...] = (
    # ---- income statement ----
    CoreMetric(
        name="revenue",
        source_concept="us-gaap:Revenues",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD",
        description="Total revenue (us-gaap:Revenues).",
    ),
    CoreMetric(
        name="gross_profit",
        source_concept="us-gaap:GrossProfit",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD",
        description="Revenue minus cost of goods sold.",
    ),
    CoreMetric(
        name="operating_income",
        source_concept="us-gaap:OperatingIncomeLoss",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD",
        description="Operating income (loss).",
    ),
    CoreMetric(
        name="net_income",
        source_concept="us-gaap:NetIncomeLoss",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD",
        description="Net income (loss) attributable to all shareholders.",
    ),
    CoreMetric(
        name="research_and_development",
        source_concept="us-gaap:ResearchAndDevelopmentExpense",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD",
        description="R&D expense for the period.",
    ),
    CoreMetric(
        name="eps_basic",
        source_concept="us-gaap:EarningsPerShareBasic",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD/shares",
        description="Basic earnings per share.",
    ),
    CoreMetric(
        name="eps_diluted",
        source_concept="us-gaap:EarningsPerShareDiluted",
        period_type=PeriodType.duration,
        statement=Statement.income,
        unit="USD/shares",
        description="Diluted earnings per share.",
    ),
    # ---- balance sheet ----
    CoreMetric(
        name="total_assets",
        source_concept="us-gaap:Assets",
        period_type=PeriodType.instant,
        statement=Statement.balance,
        unit="USD",
        description="Total assets at period end.",
    ),
    CoreMetric(
        name="total_liabilities",
        source_concept="us-gaap:Liabilities",
        period_type=PeriodType.instant,
        statement=Statement.balance,
        unit="USD",
        description="Total liabilities at period end.",
    ),
    CoreMetric(
        name="stockholders_equity",
        source_concept="us-gaap:StockholdersEquity",
        period_type=PeriodType.instant,
        statement=Statement.balance,
        unit="USD",
        description="Stockholders' equity at period end.",
    ),
    CoreMetric(
        name="cash_and_equivalents",
        source_concept="us-gaap:CashAndCashEquivalentsAtCarryingValue",
        period_type=PeriodType.instant,
        statement=Statement.balance,
        unit="USD",
        description="Cash and cash equivalents at carrying value.",
    ),
    CoreMetric(
        name="long_term_debt",
        source_concept="us-gaap:LongTermDebt",
        period_type=PeriodType.instant,
        statement=Statement.balance,
        unit="USD",
        description="Long-term debt at period end.",
    ),
    CoreMetric(
        name="shares_outstanding",
        source_concept="us-gaap:CommonStockSharesOutstanding",
        period_type=PeriodType.instant,
        statement=Statement.balance,
        unit="shares",
        description="Common shares outstanding at period end.",
    ),
    # ---- cash flow ----
    CoreMetric(
        name="operating_cash_flow",
        source_concept="us-gaap:NetCashProvidedByUsedInOperatingActivities",
        period_type=PeriodType.duration,
        statement=Statement.cash_flow,
        unit="USD",
        description="Net cash provided by (used in) operating activities.",
    ),
    CoreMetric(
        name="capex",
        source_concept="us-gaap:PaymentsToAcquirePropertyPlantAndEquipment",
        period_type=PeriodType.duration,
        statement=Statement.cash_flow,
        unit="USD",
        description="Cash outflow for property, plant, and equipment (capex proxy).",
    ),
)


# Reverse lookup: bare us-gaap concept (no ``us-gaap:`` prefix) → CoreMetric.
# The companyfacts JSON keys concepts under ``facts['us-gaap']`` without the
# prefix, so this is the form the parser actually compares against.
CORE_METRICS_BY_CONCEPT: dict[str, CoreMetric] = {
    m.source_concept.split(":", 1)[-1]: m for m in CORE_METRICS
}


__all__ = ["CORE_METRICS", "CORE_METRICS_BY_CONCEPT", "CoreMetric"]
