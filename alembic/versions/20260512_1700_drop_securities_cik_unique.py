"""drop securities.cik UNIQUE so multi-class issuers can share a CIK

The original schema enforced one Security per CIK. That's wrong for
multi-class issuers: BRK-A and BRK-B legitimately share CIK 1067983;
the same applies to GOOGL/GOOG, BF-A/BF-B, and a long tail of
preferred / baby-bond series whose CIK is the parent's. The CIK
resolver (see :mod:`equity_research.data.ingestion.edgar.cik_resolver`)
needs to assign the same CIK to those rows.

We replace the unique constraint with a non-unique btree index so
lookups by ``cik`` stay O(log n). NULLs remain allowed; nothing else
about the column changes.

The EDGAR loader's ``_upsert_security`` picks the first matching
``Security`` row by CIK and binds facts to its ``security_id``. With
multiple rows per CIK that becomes "any matching row, deterministic
within a transaction". For universe construction we only need
``shares_outstanding`` for the most-liquid class of an issuer; the
operator can shape that with the override file or by accepting the
loader's pick.

Revision ID: 0004_drop_cik_unique
Revises: 0003_widen_ticker
Create Date: 2026-05-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_drop_cik_unique"
down_revision: str | None = "0003_widen_ticker"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("securities_cik_key", "securities", type_="unique")
    op.create_index("ix_securities_cik", "securities", ["cik"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_securities_cik", table_name="securities")
    op.create_unique_constraint("securities_cik_key", "securities", ["cik"])
