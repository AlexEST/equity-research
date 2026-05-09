"""Seed the SPY benchmark security into Postgres.

SPY is an ETF and our universe loader (4a) deliberately filters
ETFs out of the research universe. The benchmark still needs to
exist in ``securities`` + ``security_tickers`` so the prices loader
(4b) can resolve ``SPY -> security_id`` and write its parquet
history.

Idempotent: running twice is a no-op.

Usage::

    uv run python -m scripts.seed_spy
"""

from __future__ import annotations

import sys
from datetime import date

import sqlalchemy as sa

from equity_research.data.storage.models import (
    AssetType,
    Security,
    SecurityTicker,
)
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger

_log = get_logger(__name__)

_SPY_ISIN = "US78462F1030"
_SPY_TICKER = "SPY"
_SPY_EXCHANGE = "ARCA"  # short form; primary_exchange is VARCHAR(8)
_SPY_NAME = "SPDR S&P 500 ETF Trust"
_SPY_INCEPTION = date(1993, 1, 22)


def main() -> int:
    configure_logging()
    with session_scope() as session:
        existing = session.scalar(sa.select(Security).where(Security.isin == _SPY_ISIN))
        if existing is not None:
            _log.info(
                "seed_spy.exists",
                security_id=existing.security_id,
                primary_exchange=existing.primary_exchange,
            )
            print(f"SPY already seeded (security_id={existing.security_id}).")
            return 0

        spy = Security(
            isin=_SPY_ISIN,
            name=_SPY_NAME,
            asset_type=AssetType.etf.value,
            primary_exchange=_SPY_EXCHANGE,
            inception_date=_SPY_INCEPTION,
        )
        session.add(spy)
        session.flush()
        session.add(
            SecurityTicker(
                security_id=spy.security_id,
                ticker=_SPY_TICKER,
                valid_from=_SPY_INCEPTION,
                valid_to=None,
            )
        )
        session.flush()
        _log.info("seed_spy.inserted", security_id=spy.security_id)
        print(f"SPY seeded (security_id={spy.security_id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
