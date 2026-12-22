"""Point-in-time share counts: one number per security per filing.

A filing can state how many shares exist in several places, and an
issuer may use any subset of them. Meta tags only the period average,
Walmart stopped tagging the balance-sheet count in 2012, and most
filings repeat last year-end's balance next to the current one. This
module is the only place that decides which number counts; the universe
rule and the market-cap panel both read it from here.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.storage.models import FundamentalsFact, MetricDefinition, Security

# Freshest and least derived first: the cover page is dated days before
# the filing, the balance sheet at period end, the average covers the
# whole period. They agree within 10% on ~95% of filings.
_SOURCES_BEST_FIRST: tuple[str, ...] = (
    "shares_outstanding_cover",
    "shares_outstanding",
    "weighted_shares_basic",
)


def load_share_counts(session: Session) -> pd.DataFrame:
    """Read every filed share count; see :func:`select_share_counts`."""
    facts = session.execute(
        sa.select(
            FundamentalsFact.security_id,
            MetricDefinition.name.label("metric"),
            FundamentalsFact.period_end,
            FundamentalsFact.filing_date,
            sa.cast(FundamentalsFact.value, sa.Float).label("value"),
        )
        .join(MetricDefinition, FundamentalsFact.metric_id == MetricDefinition.metric_id)
        .where(MetricDefinition.name.in_(_SOURCES_BEST_FIRST))
    ).all()
    issuers = session.execute(sa.select(Security.security_id, Security.cik)).all()
    return select_share_counts(
        pd.DataFrame(
            facts, columns=["security_id", "metric", "period_end", "filing_date", "value"]
        ),
        pd.DataFrame(issuers, columns=["security_id", "cik"]),
    )


def select_share_counts(facts: pd.DataFrame, issuers: pd.DataFrame) -> pd.DataFrame:
    """Pick one share count per filing and give it to all the issuer's securities.

    ``facts`` has ``security_id, metric, period_end, filing_date, value``;
    ``issuers`` has ``security_id, cik``. Returns ``security_id,
    filing_date, value``, unique per security and filing date and sorted
    by filing date.

    Facts are stored on one security per CIK, so they are matched through
    the CIK: every share class gets the issuer's count.
    """
    issuer_by_id = pd.Series(
        issuers["cik"]
        .where(issuers["cik"].notna(), "security " + issuers["security_id"].astype(str))
        .to_numpy(),
        index=issuers["security_id"].to_numpy(),
    )
    filed = facts[facts["value"] > 0]
    best = (
        filed.assign(
            issuer=filed["security_id"].map(issuer_by_id),
            source_rank=filed["metric"].map(_SOURCES_BEST_FIRST.index),
            filing_date=pd.to_datetime(filed["filing_date"]),
            period_end=pd.to_datetime(filed["period_end"]),
        )
        .sort_values(["source_rank", "period_end", "security_id"], ascending=[True, False, True])
        .drop_duplicates(["issuer", "filing_date"])
    )
    holders = pd.DataFrame({"security_id": issuer_by_id.index, "issuer": issuer_by_id.to_numpy()})
    return (
        holders.merge(best[["issuer", "filing_date", "value"]], on="issuer")
        .drop(columns="issuer")
        .sort_values(["filing_date", "security_id"], ignore_index=True)
    )


def latest_share_counts(share_counts: pd.DataFrame, as_of: date) -> dict[int, float]:
    """Each security's count from its last filing made before ``as_of``."""
    known = share_counts[share_counts["filing_date"] < pd.Timestamp(as_of)]
    latest = known.drop_duplicates("security_id", keep="last")
    return {
        int(security_id): float(value)
        for security_id, value in zip(latest["security_id"], latest["value"], strict=True)
    }


__all__ = ["latest_share_counts", "load_share_counts", "select_share_counts"]
