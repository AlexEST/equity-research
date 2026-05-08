"""End-to-end schema test: insert securities (and ticker history), query back,
verify the EXCLUDE GIST constraint actually rejects overlapping ticker ranges.
"""

from __future__ import annotations

from datetime import date

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from equity_research.data.storage.models import (
    AssetType,
    Security,
    SecurityTicker,
)

pytestmark = pytest.mark.integration


def test_insert_and_query_security_with_ticker(db_session: Session) -> None:
    apple = Security(
        cik="0000320193",
        isin="US0378331005",
        name="Apple Inc.",
        asset_type=AssetType.common_stock.value,
        primary_exchange="NASDAQ",
        inception_date=date(1980, 12, 12),
    )
    apple.tickers.append(
        SecurityTicker(
            ticker="AAPL",
            valid_from=date(1980, 12, 12),
            valid_to=None,
        )
    )

    db_session.add(apple)
    db_session.flush()
    db_session.refresh(apple)

    assert apple.security_id is not None
    assert apple.created_at is not None  # server-default populated

    fetched = db_session.scalar(
        sa.select(Security).where(Security.cik == "0000320193")
    )
    assert fetched is not None
    assert fetched.name == "Apple Inc."
    assert fetched.primary_exchange == "NASDAQ"
    assert len(fetched.tickers) == 1
    assert fetched.tickers[0].ticker == "AAPL"
    assert fetched.tickers[0].valid_to is None


def test_overlapping_ticker_ranges_rejected_by_exclude_constraint(
    db_session: Session,
) -> None:
    """Two ticker-history rows for the same security with overlapping
    [valid_from, valid_to) intervals must be rejected by
    ``exc_security_tickers_no_overlap``.
    """
    sec = Security(
        cik="0000999999",
        name="Overlap Test Co.",
        asset_type=AssetType.common_stock.value,
    )
    sec.tickers.append(
        SecurityTicker(
            ticker="OLD1",
            valid_from=date(2020, 1, 1),
            valid_to=date(2023, 1, 1),
        )
    )
    # Overlaps with the prior interval (2022 < 2023).
    sec.tickers.append(
        SecurityTicker(
            ticker="OLD2",
            valid_from=date(2022, 1, 1),
            valid_to=None,
        )
    )
    db_session.add(sec)

    with pytest.raises(IntegrityError):
        db_session.flush()


def test_check_constraint_rejects_inverted_validity_range(
    db_session: Session,
) -> None:
    """``ck_security_tickers_valid_range`` rejects ``valid_to <= valid_from``."""
    sec = Security(name="Bad Range Co.", asset_type=AssetType.common_stock.value)
    sec.tickers.append(
        SecurityTicker(
            ticker="BAD",
            valid_from=date(2020, 6, 1),
            valid_to=date(2020, 6, 1),  # equal — must be strictly greater
        )
    )
    db_session.add(sec)
    with pytest.raises(IntegrityError):
        db_session.flush()
