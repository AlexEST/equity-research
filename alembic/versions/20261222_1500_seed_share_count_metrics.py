"""seed the cover-page and weighted-average share counts

About a quarter of issuers in the EDGAR scope never tag
``us-gaap:CommonStockSharesOutstanding`` and so had no market cap at
all. The catalog now also carries the two other places a filing states
its share count. A fresh database already gets both from
``0002_seed_core_metrics`` (it reads the live catalog); this migration
adds them to databases seeded before.

Facts appear after re-running the EDGAR loader; it reads the on-disk
cache and skips facts it already stored.

Revision ID: 0005_share_count_metrics
Revises: 0004_drop_cik_unique
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert as pg_insert

from equity_research.data.ingestion.edgar.metrics import CORE_METRICS

revision: str = "0005_share_count_metrics"
down_revision: str | None = "0004_drop_cik_unique"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADDED = ("shares_outstanding_cover", "weighted_shares_basic")


def upgrade() -> None:
    metric_definitions = sa.table(
        "metric_definitions",
        sa.column("name", sa.String),
        sa.column("source", sa.String),
        sa.column("source_concept", sa.String),
        sa.column("period_type", sa.String),
        sa.column("statement", sa.String),
        sa.column("unit", sa.String),
        sa.column("description", sa.Text),
    )
    rows = [
        {
            "name": m.name,
            "source": "edgar",
            "source_concept": m.source_concept,
            "period_type": m.period_type.value,
            "statement": m.statement.value,
            "unit": m.unit,
            "description": m.description,
        }
        for m in CORE_METRICS
        if m.name in _ADDED
    ]
    op.execute(
        pg_insert(metric_definitions)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["name"])
    )


def downgrade() -> None:
    metrics = sa.table("metric_definitions", sa.column("metric_id"), sa.column("name"))
    facts = sa.table("fundamentals_facts", sa.column("metric_id"))
    added = sa.select(metrics.c.metric_id).where(metrics.c.name.in_(_ADDED))
    # The facts reference the metric with ON DELETE RESTRICT.
    op.execute(sa.delete(facts).where(facts.c.metric_id.in_(added)))
    op.execute(sa.delete(metrics).where(metrics.c.name.in_(_ADDED)))
