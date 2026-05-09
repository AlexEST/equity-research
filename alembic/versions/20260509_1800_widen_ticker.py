"""widen security_tickers.ticker for preferred/warrant codes

Real EODHD universe ships codes like ``CHSP-P-A-CL`` (12 chars) for
preferred-share / warrant variants. The original VARCHAR(10) limit
truncated those rows on insert.

Revision ID: 0003_widen_ticker
Revises: 0002_seed_core_metrics
Create Date: 2026-05-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_widen_ticker"
down_revision: str | None = "0002_seed_core_metrics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "security_tickers",
        "ticker",
        type_=sa.String(20),
        existing_type=sa.String(10),
    )


def downgrade() -> None:
    op.alter_column(
        "security_tickers",
        "ticker",
        type_=sa.String(10),
        existing_type=sa.String(20),
    )
