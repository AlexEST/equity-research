"""Seed the MTUM and USMV factor-ETF benchmarks into Postgres.

Both ETFs sit outside the trading universe (the 4a loader filters
``etf`` out) but the combined-portfolio report compares momentum and
low-vol sleeves against them as the canonical "buy the factor ETF
instead" reference. They need to exist in ``securities`` +
``security_tickers`` so the prices loader (4b) can resolve them and
write parquet history.

Idempotent: running twice is a no-op for each ETF independently.

Usage::

    uv run python -m scripts.seed_factor_etfs

After seeding, fetch prices the same way as SPY::

    uv run python -m scripts.ingest_eodhd --mode prices --ticker MTUM \\
        --primary-exchange "ARCA"
    uv run python -m scripts.ingest_eodhd --mode prices --ticker USMV \\
        --primary-exchange "BATS"
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class _EtfSeed:
    isin: str
    ticker: str
    exchange: str
    name: str
    inception_date: date


_ETFS: tuple[_EtfSeed, ...] = (
    _EtfSeed(
        # iShares MSCI USA Momentum Factor ETF — listed 2013-04-16.
        isin="US46434V6320",
        ticker="MTUM",
        exchange="BATS",
        name="iShares MSCI USA Momentum Factor ETF",
        inception_date=date(2013, 4, 16),
    ),
    _EtfSeed(
        # iShares MSCI USA Min Vol Factor ETF — listed 2011-10-18.
        isin="US46429B6691",
        ticker="USMV",
        exchange="BATS",
        name="iShares MSCI USA Min Vol Factor ETF",
        inception_date=date(2011, 10, 18),
    ),
)


def main() -> int:
    configure_logging()
    inserted = 0
    existing = 0
    with session_scope() as session:
        for etf in _ETFS:
            row = session.scalar(sa.select(Security).where(Security.isin == etf.isin))
            if row is not None:
                _log.info(
                    "seed_factor_etfs.exists",
                    ticker=etf.ticker,
                    security_id=row.security_id,
                )
                existing += 1
                continue
            sec = Security(
                isin=etf.isin,
                name=etf.name,
                asset_type=AssetType.etf.value,
                primary_exchange=etf.exchange,
                inception_date=etf.inception_date,
            )
            session.add(sec)
            session.flush()
            session.add(
                SecurityTicker(
                    security_id=sec.security_id,
                    ticker=etf.ticker,
                    valid_from=etf.inception_date,
                    valid_to=None,
                )
            )
            session.flush()
            _log.info(
                "seed_factor_etfs.inserted",
                ticker=etf.ticker,
                security_id=sec.security_id,
            )
            inserted += 1
    print(f"Factor ETFs: inserted {inserted}, already-present {existing}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
