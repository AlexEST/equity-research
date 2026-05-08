"""initial schema: bitemporal data store

Creates seven tables:
    securities, security_tickers, corporate_actions,
    metric_definitions, fundamentals_facts,
    universes, universe_memberships

Enables btree_gist (needed by EXCLUDE GIST constraints with integer
equality columns) and declares two non-overlap constraints over
``daterange(valid_from, COALESCE(valid_to, 'infinity'), '[)')``.

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # btree_gist lets EXCLUDE USING gist combine `=` on integers (security_id,
    # universe_id) with `&&` on a daterange expression in the same constraint.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "securities",
        sa.Column("security_id", sa.BigInteger, primary_key=True),
        sa.Column("cik", sa.String(10), unique=True, nullable=True),
        sa.Column("isin", sa.String(12), unique=True, nullable=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("asset_type", sa.String(16), nullable=False),
        sa.Column("primary_exchange", sa.String(8), nullable=True),
        sa.Column("inception_date", sa.Date, nullable=True),
        sa.Column("delisting_date", sa.Date, nullable=True),
        sa.Column("delisting_reason", sa.String(20), nullable=True),
        sa.Column(
            "successor_security_id",
            sa.BigInteger,
            sa.ForeignKey("securities.security_id"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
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

    op.create_table(
        "security_tickers",
        sa.Column("security_ticker_id", sa.BigInteger, primary_key=True),
        sa.Column(
            "security_id",
            sa.BigInteger,
            sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(10), nullable=False),
        sa.Column("valid_from", sa.Date, nullable=False),
        sa.Column("valid_to", sa.Date, nullable=True),
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_to > valid_from",
            name="ck_security_tickers_valid_range",
        ),
    )
    op.create_index(
        "ix_security_tickers_security_id", "security_tickers", ["security_id"]
    )
    op.create_index("ix_security_tickers_ticker", "security_tickers", ["ticker"])
    op.execute(
        """
        ALTER TABLE security_tickers ADD CONSTRAINT exc_security_tickers_no_overlap
        EXCLUDE USING gist (
            security_id WITH =,
            daterange(valid_from, COALESCE(valid_to, 'infinity'::date), '[)') WITH &&
        )
        """
    )

    op.create_table(
        "corporate_actions",
        sa.Column("action_id", sa.BigInteger, primary_key=True),
        sa.Column(
            "security_id",
            sa.BigInteger,
            sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(20), nullable=False),
        sa.Column("effective_date", sa.Date, nullable=False),
        sa.Column("knowable_date", sa.Date, nullable=False),
        sa.Column("payload", postgresql.JSONB, nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "knowable_date <= effective_date",
            name="ck_corp_actions_knowable_before_effective",
        ),
    )
    op.create_index(
        "ix_corp_actions_security_effective",
        "corporate_actions",
        ["security_id", "effective_date"],
    )
    op.create_index(
        "ix_corp_actions_knowable", "corporate_actions", ["knowable_date"]
    )

    op.create_table(
        "metric_definitions",
        sa.Column("metric_id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), unique=True, nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("source_concept", sa.String(128), nullable=True),
        sa.Column("period_type", sa.String(8), nullable=False),
        sa.Column("statement", sa.String(16), nullable=True),
        sa.Column("unit", sa.String(16), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
    )

    op.create_table(
        "fundamentals_facts",
        sa.Column("fact_id", sa.BigInteger, primary_key=True),
        sa.Column(
            "security_id",
            sa.BigInteger,
            sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "metric_id",
            sa.Integer,
            sa.ForeignKey("metric_definitions.metric_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("period_end", sa.Date, nullable=False),
        sa.Column("period_start", sa.Date, nullable=True),
        sa.Column("fiscal_period", sa.String(8), nullable=True),
        sa.Column("filing_date", sa.Date, nullable=False),
        sa.Column("accession_number", sa.String(20), nullable=True),
        sa.Column("value", sa.Numeric(28, 6), nullable=False),
        sa.Column(
            "is_restatement",
            sa.Boolean,
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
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
    # Hot path: "as of date X, latest filing per (security, metric, period)".
    # DESC on filing_date lets the index serve the lookup directly.
    op.execute(
        "CREATE INDEX ix_fund_facts_pit_lookup ON fundamentals_facts "
        "(security_id, metric_id, period_end, filing_date DESC)"
    )
    op.create_index(
        "ix_fund_facts_filing_date", "fundamentals_facts", ["filing_date"]
    )

    op.create_table(
        "universes",
        sa.Column("universe_id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), unique=True, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
    )

    op.create_table(
        "universe_memberships",
        sa.Column("membership_id", sa.BigInteger, primary_key=True),
        sa.Column(
            "universe_id",
            sa.Integer,
            sa.ForeignKey("universes.universe_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "security_id",
            sa.BigInteger,
            sa.ForeignKey("securities.security_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("valid_from", sa.Date, nullable=False),
        sa.Column("valid_to", sa.Date, nullable=True),
        sa.Column("weight", sa.Numeric(10, 8), nullable=True),
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_to > valid_from",
            name="ck_univ_mem_valid_range",
        ),
    )
    op.create_index(
        "ix_univ_mem_lookup",
        "universe_memberships",
        ["universe_id", "valid_from", "valid_to"],
    )
    op.execute(
        """
        ALTER TABLE universe_memberships ADD CONSTRAINT exc_univ_mem_no_overlap
        EXCLUDE USING gist (
            universe_id WITH =,
            security_id WITH =,
            daterange(valid_from, COALESCE(valid_to, 'infinity'::date), '[)') WITH &&
        )
        """
    )


def downgrade() -> None:
    op.drop_table("universe_memberships")
    op.drop_table("universes")
    op.execute("DROP INDEX IF EXISTS ix_fund_facts_filing_date")
    op.execute("DROP INDEX IF EXISTS ix_fund_facts_pit_lookup")
    op.drop_table("fundamentals_facts")
    op.drop_table("metric_definitions")
    op.drop_table("corporate_actions")
    op.drop_table("security_tickers")
    op.drop_table("securities")
    op.execute("DROP EXTENSION IF EXISTS btree_gist")
