"""Point-in-time share counts: how many shares each security had, by day.

A filing can state how many shares exist in several places, and an
issuer may use any subset of them. Meta tags only the period average,
Walmart stopped tagging the balance-sheet count in 2012, and most
filings repeat last year-end's balance next to the current one. Some
state a number in the wrong unit: Hexcel's cover page once claimed 81
trillion shares. And between two filings a split changes the count at
once. This module is the only place that decides which number counts;
the universe rule and the market-cap panel both read it from here.

The count is meant to be multiplied by the vendor's raw close, so where
that close is wrong by a known factor the count carries the inverse.
"""

from __future__ import annotations

from datetime import date
from fractions import Fraction

import numpy as np
import pandas as pd
import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.storage.models import (
    CorporateAction,
    CorporateActionType,
    FundamentalsFact,
    MetricDefinition,
    Security,
)

_COVER, _BALANCE, _WEIGHTED = (
    "shares_outstanding_cover",
    "shares_outstanding",
    "weighted_shares_basic",
)
# Freshest and least derived first: the cover page is dated days before
# the filing, the balance sheet at period end, the average covers the
# whole period. They agree within 10% on ~95% of filings.
_SOURCES_BEST_FIRST: tuple[str, ...] = (_COVER, _BALANCE, _WEIGHTED)

# Real changes stay below 50x (Chipotle split 50 for 1); numbers filed in
# the wrong unit are off by 1,000 or more.
_UNIT_ERROR_RATIO = 100.0
# Five years of quarterly reports: long enough to outvote a mistake that an
# issuer repeats for several quarters (Lamar did for six).
_REFERENCE_FILINGS = 20
# A cover count can exceed the other two after an offering or a merger. One
# below half of both is a typo: 20,637,666 for NetApp's 206 million.
_LOWEST_COVER_SHARE_OF_OTHERS = 0.5

# 10-Q filers close a period every three months, 20-F filers once a year.
_LONGEST_QUARTER_DAYS = 120

# Issuers that report on 10-K but trade in the US as depositary receipts
# for several ordinary shares each: BeiGene, Zai Lab, Structure
# Therapeutics. The ratio is not in the data, so count x price is not
# their market cap.
_DEPOSITARY_ISSUERS_ON_10K = frozenset({"0001651308", "0001704292", "0001888886"})

# The vendor also lists spin-offs as splits, with the price drop as the ratio
# (HP Inc. 2.202 when HPE left). Those leave the count alone. Splits have
# ratios of small whole numbers.
_LARGEST_SPLIT_DENOMINATOR = 20
_SPLIT_RATIO_TOLERANCE = 1e-5

# Splits that the vendor reports but the issuer never made: the filed counts
# do not move. The vendor's raw prices before them are too high by the ratio.
_PHANTOM_SPLITS = frozenset(
    {
        ("0000899629", date(2012, 10, 10)),  # Acadia Realty, 2 for 1
        ("0000899629", date(2013, 11, 22)),  # Acadia Realty, 156 for 1
        ("0000899629", date(2014, 12, 9)),  # Acadia Realty, 10 for 1
        ("0001097864", date(2014, 3, 11)),  # ON Semiconductor, 10 for 1
        ("0001307954", date(2014, 7, 4)),  # Huntsman, 10 for 1
        ("0001214816", date(2014, 9, 12)),  # Axis Capital, 5 for 1
        ("0001506307", date(2015, 1, 20)),  # Kinder Morgan, 10 for 1
    }
)


def load_share_counts(session: Session) -> pd.DataFrame:
    """Read every filed share count and split; see :func:`select_share_counts`."""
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
    splits = session.execute(
        sa.select(
            CorporateAction.security_id, CorporateAction.effective_date, CorporateAction.payload
        ).where(CorporateAction.action_type == CorporateActionType.stock_split.value)
    ).all()
    return select_share_counts(
        pd.DataFrame(
            facts, columns=["security_id", "metric", "period_end", "filing_date", "value"]
        ),
        pd.DataFrame(issuers, columns=["security_id", "cik"]),
        pd.DataFrame(
            [
                (security_id, effective_date, payload["ratio_to"] / payload["ratio_from"])
                for security_id, effective_date, payload in splits
            ],
            columns=["security_id", "effective_date", "ratio"],
        ),
    )


def select_share_counts(
    facts: pd.DataFrame, issuers: pd.DataFrame, splits: pd.DataFrame
) -> pd.DataFrame:
    """Each security's share count, one row per day on which it changed.

    ``facts`` has ``security_id, metric, period_end, filing_date, value``;
    ``issuers`` has ``security_id, cik``; ``splits`` has ``security_id,
    effective_date, ratio`` (10.0 for 10-for-1). Returns ``security_id,
    known_on, value``, unique per security and day and sorted by day.

    Facts are stored on one security per CIK, so they are matched through
    the CIK: every share class gets the issuer's count.
    """
    issuer_by_id = pd.Series(
        issuers["cik"]
        .where(issuers["cik"].notna(), "security " + issuers["security_id"].astype(str))
        .to_numpy(),
        index=issuers["security_id"].to_numpy(),
    )
    filed = _best_count_per_filing(
        facts.assign(
            issuer=facts["security_id"].map(issuer_by_id),
            known_on=pd.to_datetime(facts["filing_date"]),
        )
    )
    holders = pd.DataFrame({"security_id": issuer_by_id.index, "issuer": issuer_by_id.to_numpy()})
    counts = holders.merge(filed, on="issuer")
    real_or_phantom = splits[splits["ratio"].map(_is_split_ratio).astype(bool)]
    return _with_splits(_in_vendor_price_units(counts, real_or_phantom), real_or_phantom)


def _best_count_per_filing(facts: pd.DataFrame) -> pd.DataFrame:
    """``issuer, known_on, value`` for every filing with a usable count."""
    if not facts.empty and set(facts["metric"]) == {_BALANCE}:
        raise ValueError(
            f"only {_BALANCE} facts are loaded; run ingest_edgar to add {_COVER} and {_WEIGHTED}"
        )
    # A filing repeats earlier periods for comparison; keep the current one.
    stated = (
        facts.assign(period_end=pd.to_datetime(facts["period_end"]))
        .sort_values(["period_end", "security_id"], ascending=[False, True])
        .drop_duplicates(["issuer", "known_on", "metric"])
        .pivot(index=["issuer", "known_on"], columns="metric", values="value")
        .reindex(columns=list(_SOURCES_BEST_FIRST))
        .astype("float64")
        .sort_index()
    )
    counts = stated[~_is_foreign(stated, facts)]
    counts = counts.where(counts > 0)
    others = counts[[_BALANCE, _WEIGHTED]].min(axis=1, skipna=False)
    is_typo = counts[_COVER] < _LOWEST_COVER_SHARE_OF_OTHERS * others
    counts[_COVER] = counts[_COVER].mask(is_typo)

    magnitude = np.log10(counts)
    by_issuer = magnitude.groupby(level="issuer")
    recent = pd.concat([by_issuer.shift(lag) for lag in range(_REFERENCE_FILINGS)], axis=1)
    usual_magnitude = recent.median(axis=1)
    is_unit_error = magnitude.sub(usual_magnitude, axis=0).abs() > np.log10(_UNIT_ERROR_RATIO)

    best = counts.mask(is_unit_error).bfill(axis=1).iloc[:, 0].dropna()
    return best.rename("value").reset_index()


def _is_foreign(stated: pd.DataFrame, facts: pd.DataFrame) -> pd.Series:
    """Whether each filing counts ordinary shares behind a depositary receipt.

    That is a 20-F. The parser keeps only its balance-sheet number, so an
    issuer looks foreign until it states another count or reports two
    periods a quarter apart, as Alphabet does with nothing but balances.
    """
    period_end = (
        facts.assign(period_end=pd.to_datetime(facts["period_end"]))
        .groupby(["issuer", "known_on"])["period_end"]
        .max()
        .reindex(stated.index)
    )
    days_since_last = period_end.groupby(level="issuer").diff().dt.days
    reports_like_domestic = stated[[_COVER, _WEIGHTED]].notna().any(
        axis=1
    ) | days_since_last.between(1, _LONGEST_QUARTER_DAYS)
    seen_domestic = reports_like_domestic.groupby(level="issuer").cummax()
    return ~seen_domestic | stated.index.isin(_DEPOSITARY_ISSUERS_ON_10K, level="issuer")


def _is_split_ratio(ratio: float) -> bool:
    enlargement = max(ratio, 1 / ratio)
    nearest = float(Fraction(enlargement).limit_denominator(_LARGEST_SPLIT_DENOMINATOR))
    return abs(nearest / enlargement - 1) < _SPLIT_RATIO_TOLERANCE


def _in_vendor_price_units(counts: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    """Divide the counts filed before a phantom split by its ratio.

    ``counts`` has ``security_id, issuer, known_on, value``; the split row
    itself then brings the count back to what was filed.
    """
    in_units = counts.copy()
    issuer_by_id = counts.drop_duplicates("security_id").set_index("security_id")["issuer"]
    for security_id, effective_date, ratio in zip(
        splits["security_id"], splits["effective_date"], splits["ratio"], strict=True
    ):
        if (issuer_by_id.get(security_id), effective_date) not in _PHANTOM_SPLITS:
            continue
        filed_before = (in_units["security_id"] == security_id) & (
            in_units["known_on"] < pd.Timestamp(effective_date)
        )
        in_units.loc[filed_before, "value"] /= ratio
    return in_units.drop(columns="issuer")


def _with_splits(filed: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    """Add a row on each split day: the last filed count times the splits since."""
    split_rows = pd.DataFrame(
        {
            "security_id": splits["security_id"].astype("int64"),
            "known_on": pd.to_datetime(splits["effective_date"]),
            "ratio": splits["ratio"].astype("float64"),
        }
    ).drop_duplicates(["security_id", "known_on"])
    # A filing made on the split day already counts the new shares.
    changes = (
        filed.merge(split_rows, on=["security_id", "known_on"], how="outer")
        .assign(ratio=lambda rows: rows["ratio"].where(rows["value"].isna(), 1.0))
        .sort_values(["security_id", "known_on"], ignore_index=True)
    )
    since_filing = [changes["security_id"], changes["value"].notna().cumsum()]
    grouped = changes.groupby(since_filing, sort=False)
    # No filing yet in the group (splits before the first one): stays empty.
    changes["value"] = grouped["value"].transform("first") * grouped["ratio"].cumprod()
    return (
        changes.dropna(subset="value")
        .drop(columns="ratio")
        .sort_values(["known_on", "security_id"], ignore_index=True)
    )


def latest_share_counts(share_counts: pd.DataFrame, as_of: date) -> dict[int, float]:
    """Each security's count as last known before ``as_of``."""
    known = share_counts[share_counts["known_on"] < pd.Timestamp(as_of)]
    latest = known.drop_duplicates("security_id", keep="last")
    return {
        int(security_id): float(value)
        for security_id, value in zip(latest["security_id"], latest["value"], strict=True)
    }


__all__ = ["latest_share_counts", "load_share_counts", "select_share_counts"]
