"""seed core fundamental metrics

Idempotently inserts the curated catalog defined in
``equity_research.data.ingestion.edgar.metrics.CORE_METRICS`` into
``metric_definitions``. The migration uses ``ON CONFLICT (name) DO NOTHING``
so re-running the upgrade is a no-op once the rows exist.

The catalog list is imported at migration time rather than duplicated here
to keep the source of truth in one place. If a future change adds a metric,
a new migration appends it; we do not edit this one.

Revision ID: 0002_seed_core_metrics
Revises: 0001_initial
Create Date: 2026-05-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert as pg_insert

from equity_research.data.ingestion.edgar.metrics import CORE_METRICS

revision: str = "0002_seed_core_metrics"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
    ]

    # `ON CONFLICT (name) DO NOTHING` makes the seed idempotent. We use the
    # PG-specific insert because the generic `sa.insert` has no insert-or-
    # ignore semantics and would raise 23505 on a re-run.
    op.execute(
        pg_insert(metric_definitions)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["name"])
    )


def downgrade() -> None:
    names = [m.name for m in CORE_METRICS]
    bind = op.get_bind()
    bind.execute(
        sa.text("DELETE FROM metric_definitions WHERE name = ANY(:names)"),
        {"names": names},
    )
