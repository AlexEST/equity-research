"""SQLAlchemy ORM models for the bitemporal data store.

Design rationale (full discussion in ``docs/schema.md``):

* **Surrogate ``security_id`` PK** on :class:`Security`, with ticker history in
  :class:`SecurityTicker`. Tickers change (FB→META, FCAU→STLA on merger);
  using the ticker as a foreign key would require multi-step joins to ask
  "what was security 42's ticker on date X".
* **Bitemporal fundamentals** via ``(period_end, filing_date)`` on
  :class:`FundamentalsFact`. The latest ``filing_date ≤ as_of_date`` row per
  ``(security_id, metric_id, period_end)`` is the "as-reported" value the
  backtest knew on ``as_of_date``. Restatement chain is implicit; an
  ``is_restatement`` flag is stored for fast filtering.
* **Metric catalog**: :class:`MetricDefinition` separates concept (eg
  ``us-gaap:Revenues``) from value, mirroring EDGAR's company-facts shape and
  giving us per-metric ``period_type`` (instant vs duration), unit, and
  statement classification.
* **Heterogeneous corporate actions** stored in :class:`CorporateAction` with
  a ``payload`` JSONB column. One typed column per action type would either
  proliferate tables or produce a mostly-NULL wide table.
* **Non-overlapping history intervals** for :class:`SecurityTicker` and
  :class:`UniverseMembership` are enforced at the DB level via Postgres
  ``EXCLUDE USING gist`` constraints. Those constraints are declared in the
  Alembic migration, not here, because SQLAlchemy lacks first-class support
  for them on computed expressions like ``daterange(...)``.
"""

from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, NUMERIC
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all ORM models in this project."""


# ---------------------------------------------------------------------------
# Enumerations (stored as VARCHAR; values are the persisted strings)
# ---------------------------------------------------------------------------


class AssetType(enum.StrEnum):
    common_stock = "common_stock"
    preferred_stock = "preferred_stock"
    etf = "etf"
    adr = "adr"
    other = "other"


class DelistingReason(enum.StrEnum):
    merger = "merger"
    bankruptcy = "bankruptcy"
    voluntary = "voluntary"
    acquired = "acquired"
    other = "other"


class CorporateActionType(enum.StrEnum):
    # `stock_split` rather than `split` because `enum.StrEnum` extends `str`,
    # and a member named `split` would collide with ``str.split`` under
    # mypy strict.
    stock_split = "stock_split"
    stock_dividend = "stock_dividend"
    cash_dividend = "cash_dividend"
    spinoff = "spinoff"
    merger = "merger"
    name_change = "name_change"
    ticker_change = "ticker_change"


class PeriodType(enum.StrEnum):
    """EDGAR-style fundamentals concept timing."""

    instant = "instant"  # point-in-time (e.g., total assets at period end)
    duration = "duration"  # over a period (e.g., revenue over a quarter)


class Statement(enum.StrEnum):
    income = "income"
    balance = "balance"
    cash_flow = "cash_flow"
    equity = "equity"
    metadata = "metadata"
    derived = "derived"


# ---------------------------------------------------------------------------
# Securities
# ---------------------------------------------------------------------------


class Security(Base):
    """Master security record.

    The surrogate ``security_id`` is the canonical reference used by every
    other table. Identifiers that *can* change over a security's lifetime
    (ticker, exchange) are stored either in dedicated history tables
    (:class:`SecurityTicker`) or as the most-recent value here.

    ``cik`` is indexed but **not** unique: multi-class issuers (BRK-A and
    BRK-B, GOOGL and GOOG, plus a long tail of preferred / baby-bond
    series) legitimately share the parent's CIK. ``isin`` is unique
    but nullable since not every issuer has one (e.g., some private
    OTC stocks).
    """

    __tablename__ = "securities"

    security_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    cik: Mapped[str | None] = mapped_column(sa.String(10), index=True, nullable=True)
    isin: Mapped[str | None] = mapped_column(sa.String(12), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(sa.Text)
    asset_type: Mapped[str] = mapped_column(sa.String(16))
    primary_exchange: Mapped[str | None] = mapped_column(sa.String(8), nullable=True)
    inception_date: Mapped[date | None] = mapped_column(sa.Date, nullable=True)
    delisting_date: Mapped[date | None] = mapped_column(sa.Date, nullable=True)
    delisting_reason: Mapped[str | None] = mapped_column(sa.String(20), nullable=True)
    successor_security_id: Mapped[int | None] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("securities.security_id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    tickers: Mapped[list[SecurityTicker]] = relationship(
        back_populates="security",
        cascade="all, delete-orphan",
        lazy="select",
    )
    actions: Mapped[list[CorporateAction]] = relationship(
        back_populates="security",
        cascade="all, delete-orphan",
        lazy="select",
    )
    fundamentals: Mapped[list[FundamentalsFact]] = relationship(
        back_populates="security",
        cascade="all, delete-orphan",
        lazy="select",
    )

    __table_args__ = (
        # Either both delisting fields are populated or both are NULL.
        sa.CheckConstraint(
            "(delisting_date IS NULL) = (delisting_reason IS NULL)",
            name="ck_securities_delisting_complete",
        ),
        sa.CheckConstraint(
            "(delisting_date IS NULL) OR (inception_date IS NULL) "
            "OR (delisting_date >= inception_date)",
            name="ck_securities_delist_after_inception",
        ),
    )


class SecurityTicker(Base):
    """Ticker history for a security.

    Closed-open intervals: ``valid_from`` inclusive, ``valid_to`` exclusive.
    A NULL ``valid_to`` means the ticker is currently active. Non-overlap
    per security is enforced by ``exc_security_tickers_no_overlap`` (an
    ``EXCLUDE USING gist`` constraint declared in the initial migration).
    """

    __tablename__ = "security_tickers"

    security_ticker_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    security_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
        index=True,
    )
    ticker: Mapped[str] = mapped_column(sa.String(20), index=True)
    valid_from: Mapped[date] = mapped_column(sa.Date)
    valid_to: Mapped[date | None] = mapped_column(sa.Date, nullable=True)

    security: Mapped[Security] = relationship(back_populates="tickers")

    __table_args__ = (
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_to > valid_from",
            name="ck_security_tickers_valid_range",
        ),
    )


# ---------------------------------------------------------------------------
# Corporate actions
# ---------------------------------------------------------------------------


class CorporateAction(Base):
    """Splits, dividends, spinoffs, M&A, name/ticker changes.

    Action-specific fields live in ``payload`` (JSONB). Validation of the
    payload shape per ``action_type`` is enforced in application code, not
    by the DB, because the shape is heterogeneous and evolves with new
    sources. ``effective_date`` is the ex-date for splits/dividends and the
    legal effective date for M&A; ``knowable_date`` is when the action first
    became public (announcement date).
    """

    __tablename__ = "corporate_actions"

    action_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    security_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
    )
    action_type: Mapped[str] = mapped_column(sa.String(20))
    effective_date: Mapped[date] = mapped_column(sa.Date)
    knowable_date: Mapped[date] = mapped_column(sa.Date)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(sa.String(20))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    security: Mapped[Security] = relationship(back_populates="actions")

    __table_args__ = (
        sa.Index("ix_corp_actions_security_effective", "security_id", "effective_date"),
        sa.Index("ix_corp_actions_knowable", "knowable_date"),
        sa.CheckConstraint(
            "knowable_date <= effective_date",
            name="ck_corp_actions_knowable_before_effective",
        ),
    )


# ---------------------------------------------------------------------------
# Fundamentals
# ---------------------------------------------------------------------------


class MetricDefinition(Base):
    """Catalog of fundamental metrics.

    Maps a canonical ``name`` (e.g. ``revenue``) to its source concept (e.g.
    ``us-gaap:Revenues``) plus typing metadata: ``period_type`` (instant vs
    duration), unit, and statement classification.
    """

    __tablename__ = "metric_definitions"

    metric_id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(64), unique=True)
    source: Mapped[str] = mapped_column(sa.String(20))
    source_concept: Mapped[str | None] = mapped_column(sa.String(128), nullable=True)
    period_type: Mapped[str] = mapped_column(sa.String(8))
    statement: Mapped[str | None] = mapped_column(sa.String(16), nullable=True)
    unit: Mapped[str | None] = mapped_column(sa.String(16), nullable=True)
    description: Mapped[str | None] = mapped_column(sa.Text, nullable=True)


class FundamentalsFact(Base):
    """Bitemporal fundamentals fact: one (security, metric, period_end) value
    as observed at one ``filing_date``.

    Effective time
        ``period_end`` (and optional ``period_start`` for duration metrics).

    Knowable time
        ``filing_date`` — the date the value first became public.

    Point-in-time query
        At ``as_of_date``, the row with the largest ``filing_date <=
        as_of_date`` per ``(security_id, metric_id, period_end)`` is what
        the backtest "knew". The restatement chain is implicit: an earlier
        filing for the same triple is automatically superseded by a later
        one whose ``filing_date`` falls before ``as_of_date``.

    The ``is_restatement`` boolean is stored for indexing convenience (so
    "give me all restatements" doesn't require a self-join), but it is
    derivable from the row's position in the chain.
    """

    __tablename__ = "fundamentals_facts"

    fact_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    security_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
    )
    metric_id: Mapped[int] = mapped_column(
        sa.Integer,
        sa.ForeignKey("metric_definitions.metric_id", ondelete="RESTRICT"),
    )
    period_end: Mapped[date] = mapped_column(sa.Date)
    period_start: Mapped[date | None] = mapped_column(sa.Date, nullable=True)
    fiscal_period: Mapped[str | None] = mapped_column(sa.String(8), nullable=True)
    filing_date: Mapped[date] = mapped_column(sa.Date)
    accession_number: Mapped[str | None] = mapped_column(sa.String(20), nullable=True)
    value: Mapped[Decimal] = mapped_column(NUMERIC(28, 6))
    is_restatement: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.text("false"))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )

    security: Mapped[Security] = relationship(back_populates="fundamentals")
    metric: Mapped[MetricDefinition] = relationship()

    __table_args__ = (
        sa.UniqueConstraint(
            "security_id",
            "metric_id",
            "period_end",
            "filing_date",
            name="uq_fund_facts_pit_key",
        ),
        sa.CheckConstraint(
            "period_start IS NULL OR period_start < period_end",
            name="ck_fund_facts_period_order",
        ),
        sa.CheckConstraint(
            "filing_date >= period_end",
            name="ck_fund_facts_filing_after_period",
        ),
    )


# ---------------------------------------------------------------------------
# Universes
# ---------------------------------------------------------------------------


class Universe(Base):
    __tablename__ = "universes"

    universe_id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(64), unique=True)
    description: Mapped[str | None] = mapped_column(sa.Text, nullable=True)

    memberships: Mapped[list[UniverseMembership]] = relationship(
        back_populates="universe",
        cascade="all, delete-orphan",
    )


class UniverseMembership(Base):
    """A security's membership in a universe over a closed-open interval.

    ``valid_to`` NULL means "still in the universe". ``weight`` is optional
    (some backtests treat membership as binary; index-tracking ones need
    actual weights). Non-overlap per (universe, security) is enforced by
    ``exc_univ_mem_no_overlap``.
    """

    __tablename__ = "universe_memberships"

    membership_id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    universe_id: Mapped[int] = mapped_column(
        sa.Integer,
        sa.ForeignKey("universes.universe_id", ondelete="CASCADE"),
    )
    security_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
    )
    valid_from: Mapped[date] = mapped_column(sa.Date)
    valid_to: Mapped[date | None] = mapped_column(sa.Date, nullable=True)
    weight: Mapped[Decimal | None] = mapped_column(NUMERIC(10, 8), nullable=True)

    universe: Mapped[Universe] = relationship(back_populates="memberships")

    __table_args__ = (
        sa.Index("ix_univ_mem_lookup", "universe_id", "valid_from", "valid_to"),
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_to > valid_from",
            name="ck_univ_mem_valid_range",
        ),
    )


__all__ = [
    "AssetType",
    "Base",
    "CorporateAction",
    "CorporateActionType",
    "DelistingReason",
    "FundamentalsFact",
    "MetricDefinition",
    "PeriodType",
    "Security",
    "SecurityTicker",
    "Statement",
    "Universe",
    "UniverseMembership",
]
