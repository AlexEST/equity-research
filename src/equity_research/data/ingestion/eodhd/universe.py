"""Universe loader: EODHD symbol lists → ``securities`` + ``security_tickers``.

The All World Extended plan exposes one ticker list per exchange group
(e.g. ``"US"``) with two disjoint slices: active (``?delisted=0``) and
delisted (``?delisted=1``). For a survivorship-bias-free universe we
need both, merged.

What this module does **not** do (yet):

* It does not pull a precise ``delisting_date`` per row — the
  exchange-symbol-list response carries no per-row date. We mark rows
  from the delisted slice with ``delisting_date = today()`` as a
  placeholder; the real delisting date is recovered later from the
  ``/eod`` last-bar in step 4b (per-ticker prices).
* It does not assign issuers to a named ``Universe`` (Russell 1000 etc.);
  that's the construction step (step 5).

Filter on this slice (per user directive 2026-05-09): ``Common Stock``
and ``Preferred Stock`` on NYSE / NASDAQ / AMEX. PINK / OTC / BATS and
funds/ETFs are dropped before any DB write.

Idempotency: re-running the loader against the same EODHD snapshot is a
no-op. Re-running after the snapshot changes (new IPOs, new delistings,
ticker renames) only writes the deltas.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

import sqlalchemy as sa
from sqlalchemy.orm import Session

from equity_research.data.ingestion.eodhd.client import EodhdClient
from equity_research.data.ingestion.eodhd.parser import parse_exchange_symbols
from equity_research.data.ingestion.eodhd.schema import ExchangeSymbol
from equity_research.data.storage.models import (
    AssetType,
    CorporateAction,
    CorporateActionType,
    DelistingReason,
    Security,
    SecurityTicker,
)
from equity_research.logging import get_logger

_log = get_logger(__name__)

ALLOWED_EXCHANGES: frozenset[str] = frozenset({"NYSE", "NASDAQ", "AMEX"})
ALLOWED_TYPES: frozenset[str] = frozenset({"Common Stock", "Preferred Stock"})

_TYPE_TO_ASSET_TYPE = {
    "Common Stock": AssetType.common_stock,
    "Preferred Stock": AssetType.preferred_stock,
}

# The vendor types many preferred lines, warrants, units and rights as Common
# Stock. NYSE marks them in the code: NEE-P-T, OXY-WT, BAC-WS-A, AIIA-U.
# Share classes have other letters (BRK-B, MKC-V).
_PREFERRED_CODE = re.compile(r"-P")
_WARRANT_UNIT_OR_RIGHT_CODE = re.compile(r"-[RUW]")
# Notes (AT&T, Southern, Huntington) and a warrant (Hertz) with no such mark.
# Each would otherwise carry its issuer's whole market cap.
_NOT_COMMON_UNMARKED: frozenset[str] = frozenset({"TBB", "SOJD", "SOJE", "HBANL", "HTZWW"})

_ONE_DAY = timedelta(days=1)

# Sentinel for newly-opened ticker intervals when the universe loader has
# no per-row trading-window date from the symbol list. The prices loader
# (step 4b) refines this to the first observed /eod bar.
_TICKER_VALID_FROM_SENTINEL = date(1970, 1, 1)


@dataclass
class UniverseLoadStats:
    """Counters returned by :func:`load_universe` for telemetry."""

    fetched_active: int = 0
    fetched_delisted: int = 0
    after_filter: int = 0
    securities_inserted: int = 0
    securities_updated: int = 0
    tickers_inserted: int = 0
    tickers_closed: int = 0
    delistings_recorded: int = 0
    ticker_changes_recorded: int = 0
    skipped_duplicate_isin: list[str] = field(default_factory=list)
    # Real EODHD data ships multiple tickers (warrants, preferred
    # classes) sharing a single ISIN -> they resolve to the same
    # security_id. The schema (GIST exclude) allows only one open
    # SecurityTicker per security, so we skip the secondary class
    # rather than crash. The dropped codes are recorded for audit.
    skipped_multi_class_codes: list[str] = field(default_factory=list)


def filter_symbols(symbols: Iterable[ExchangeSymbol]) -> list[ExchangeSymbol]:
    """Drop rows outside our universe scope.

    Filters per the step-4a directive: Common Stock + Preferred Stock,
    NYSE / NASDAQ / AMEX only.
    """
    return [s for s in symbols if s.type in ALLOWED_TYPES and s.exchange in ALLOWED_EXCHANGES]


def _asset_type(symbol: ExchangeSymbol) -> AssetType:
    # filter_symbols guarantees a known type for every row that gets here.
    assert symbol.type is not None
    if symbol.code in _NOT_COMMON_UNMARKED or _WARRANT_UNIT_OR_RIGHT_CODE.search(symbol.code):
        return AssetType.other
    if _PREFERRED_CODE.search(symbol.code):
        return AssetType.preferred_stock
    return _TYPE_TO_ASSET_TYPE[symbol.type]


def _without_lines_under_a_common_isin(
    symbols: list[ExchangeSymbol], common_isins: frozenset[str]
) -> list[ExchangeSymbol]:
    """Drop preferred and other lines that carry a common stock's ISIN.

    The vendor stamps JPMorgan's common ISIN on each of its preferred lines.
    Matched by ISIN, they would overwrite the common's name and type.
    """
    return [
        s for s in symbols if _asset_type(s) is AssetType.common_stock or s.isin not in common_isins
    ]


def load_universe(
    session: Session,
    *,
    client: EodhdClient,
    exchange_group: str = "US",
    as_of: date | None = None,
    force_refresh: bool = False,
) -> UniverseLoadStats:
    """Fetch active + delisted symbols, filter, and upsert to the DB.

    ``as_of`` is the date stamped on newly-opened ticker intervals and on
    placeholder ``delisting_date`` values; it defaults to today (UTC).
    Pass an explicit value in tests for reproducible writes.

    The session is committed by the caller. This function only stages
    inserts/updates and flushes within an inner ``session.begin_nested``
    so that a failure on row N does not leave rows 1..N-1 dangling.
    """
    today = as_of or date.today()
    stats = UniverseLoadStats()

    active_raw = client.fetch_exchange_symbols(
        exchange_group, delisted=False, force_refresh=force_refresh
    )
    delisted_raw = client.fetch_exchange_symbols(
        exchange_group, delisted=True, force_refresh=force_refresh
    )
    stats.fetched_active = len(active_raw)
    stats.fetched_delisted = len(delisted_raw)

    active = filter_symbols(parse_exchange_symbols(active_raw))
    delisted = filter_symbols(parse_exchange_symbols(delisted_raw))
    common_isins = frozenset(
        s.isin for s in active + delisted if s.isin and _asset_type(s) is AssetType.common_stock
    )
    active = _without_lines_under_a_common_isin(active, common_isins)
    delisted = _without_lines_under_a_common_isin(delisted, common_isins)
    stats.after_filter = len(active) + len(delisted)

    _log.info(
        "eodhd.universe.fetched",
        exchange_group=exchange_group,
        active_total=stats.fetched_active,
        delisted_total=stats.fetched_delisted,
        after_filter=stats.after_filter,
    )

    with session.begin_nested():
        for symbol in active:
            _upsert_symbol(session, symbol, today=today, is_delisted=False, stats=stats)
        for symbol in delisted:
            _upsert_symbol(session, symbol, today=today, is_delisted=True, stats=stats)
        session.flush()

    _log.info(
        "eodhd.universe.loaded",
        exchange_group=exchange_group,
        securities_inserted=stats.securities_inserted,
        securities_updated=stats.securities_updated,
        tickers_inserted=stats.tickers_inserted,
        tickers_closed=stats.tickers_closed,
        delistings_recorded=stats.delistings_recorded,
    )
    return stats


def _upsert_symbol(
    session: Session,
    symbol: ExchangeSymbol,
    *,
    today: date,
    is_delisted: bool,
    stats: UniverseLoadStats,
) -> None:
    security = _resolve_security(session, symbol, stats=stats)
    is_new = security is None
    if security is None:
        security = _insert_security(session, symbol)
        stats.securities_inserted += 1
    elif _update_security(security, symbol):
        stats.securities_updated += 1

    already_delisted = security.delisting_date is not None

    if not is_delisted and not already_delisted:
        _ensure_active_ticker(session, security, symbol, stats=stats)
    elif is_delisted and not already_delisted:
        if is_new:
            # Brand-new delisted issuer. We don't know the real ticker
            # window (the symbol list has no per-row dates), so we drop
            # a placeholder closed interval so the security is
            # resolvable by ticker on subsequent runs. Step 4b refines
            # the dates from /eod's first/last bars.
            _ensure_closed_ticker_placeholder(session, security, symbol, today=today, stats=stats)
            security.delisting_date = today
            security.delisting_reason = DelistingReason.other.value
            stats.delistings_recorded += 1
            return
        other_open = _other_open_ticker_codes(
            session, security_id=security.security_id, excluding_ticker=symbol.code
        )
        if other_open:
            # Rebrand: the matched security has another ticker still
            # active (e.g. ISIN US30303M1027 → both META and FB resolve
            # to the same security; FB shows up in the delisted slice
            # but the issuer continues trading as META). If we have an
            # open row for the retired code, close it. We deliberately
            # do **not** drop a fresh closed placeholder when no row
            # exists — that would overlap the active ticker's open
            # interval on the GIST exclusion. PIT lookups by the
            # retired code are recoverable from the ``ticker_change``
            # CA payload and from per-ticker /eod once a future pull
            # is wired for that code.
            _close_active_ticker(session, security, ticker=symbol.code, today=today, stats=stats)
            if _record_ticker_change(
                session,
                security_id=security.security_id,
                old_ticker=symbol.code,
                new_tickers=other_open,
                today=today,
            ):
                stats.ticker_changes_recorded += 1
            return
        _close_active_ticker(session, security, ticker=symbol.code, today=today, stats=stats)
        security.delisting_date = today
        security.delisting_reason = DelistingReason.other.value
        stats.delistings_recorded += 1


def _resolve_security(
    session: Session,
    symbol: ExchangeSymbol,
    *,
    stats: UniverseLoadStats,
) -> Security | None:
    """Find an existing security for this symbol, or return None.

    Preference order:

    1. Match by ISIN if EODHD shipped one and a security with that ISIN
       already exists (even if its current ticker differs — ISIN is the
       most stable identifier).
    2. Match by an active ``SecurityTicker`` whose code equals
       ``symbol.code``. This is the common path for issuers we already
       know from step-3 EDGAR ingestion.

    Caller must handle the cross-slice ISIN-collision case: when this
    function is invoked for a row in the delisted slice and the matched
    security has another ticker still open, the row is a *rebrand* of
    a continuing issuer, not a delisting. ``_upsert_symbol`` checks
    for that and routes to the ticker-change path instead of marking
    the security delisted.
    """
    if symbol.isin:
        existing = session.scalars(
            sa.select(Security).where(Security.isin == symbol.isin)
        ).one_or_none()
        if existing is not None:
            return existing

    # Look up by ticker code regardless of interval state. An active
    # interval is the canonical match; falling back to the most-recent
    # closed interval lets us re-find a delisted security that we
    # inserted on an earlier pass without ISIN.
    ticker_row = session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.ticker == symbol.code)
        .order_by(
            SecurityTicker.valid_to.is_(None).desc(),
            SecurityTicker.valid_from.desc(),
        )
        .limit(1)
    ).first()
    if ticker_row is not None:
        if symbol.isin and ticker_row.security.isin and ticker_row.security.isin != symbol.isin:
            stats.skipped_duplicate_isin.append(symbol.code)
        return ticker_row.security
    return None


def _insert_security(session: Session, symbol: ExchangeSymbol) -> Security:
    security = Security(
        isin=symbol.isin,
        name=symbol.name or symbol.code,
        asset_type=_asset_type(symbol).value,
        primary_exchange=symbol.exchange,
    )
    session.add(security)
    session.flush()  # populates security_id so SecurityTicker FK is valid
    return security


def _update_security(security: Security, symbol: ExchangeSymbol) -> bool:
    """Apply EODHD-derived updates to an existing Security.

    Returns True if any field was written. ``isin`` is only set when
    previously NULL — overwriting an existing ISIN with a divergent one
    is a data quality flag, not a silent upgrade.
    """
    changed = False
    if security.primary_exchange != symbol.exchange:
        security.primary_exchange = symbol.exchange
        changed = True
    if not security.isin and symbol.isin:
        security.isin = symbol.isin
        changed = True
    if symbol.name is not None and security.name != symbol.name:
        security.name = symbol.name
        changed = True
    new_asset_type = _asset_type(symbol).value
    if security.asset_type != new_asset_type:
        security.asset_type = new_asset_type
        changed = True
    return changed


def _ensure_active_ticker(
    session: Session,
    security: Security,
    symbol: ExchangeSymbol,
    *,
    stats: UniverseLoadStats,
) -> None:
    """If ``security`` has no open interval for ``symbol.code``, open one.

    The new interval's ``valid_from`` is the far-past sentinel — the
    universe symbol list ships no per-row trading-window date, so the
    real first-trading-date is recovered later by the prices loader's
    refinement step (4b). PIT lookups for any in-range as-of date thus
    resolve to a security as long as the ticker has been seen at all.

    Does not close stale tickers (a ticker rename is detected when EODHD
    ships a different ``Code`` for the same ISIN — handled separately).
    """
    has_open_same_code = session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == security.security_id)
        .where(SecurityTicker.ticker == symbol.code)
        .where(SecurityTicker.valid_to.is_(None))
    ).one_or_none()
    if has_open_same_code is not None:
        return

    # Schema invariant: GIST exclude allows only ONE open
    # SecurityTicker per security_id. Real EODHD data resolves
    # multi-class issuers (warrant + common, preferred + common
    # sharing an ISIN) to a single security_id; the secondary class
    # would collide with the existing open interval. Skip and
    # record for audit.
    has_other_open = session.scalars(
        sa.select(SecurityTicker.security_ticker_id)
        .where(SecurityTicker.security_id == security.security_id)
        .where(SecurityTicker.valid_to.is_(None))
        .limit(1)
    ).first()
    if has_other_open is not None:
        stats.skipped_multi_class_codes.append(symbol.code)
        return

    session.add(
        SecurityTicker(
            security_id=security.security_id,
            ticker=symbol.code,
            valid_from=_TICKER_VALID_FROM_SENTINEL,
            valid_to=None,
        )
    )
    stats.tickers_inserted += 1


def _ensure_closed_ticker_placeholder(
    session: Session,
    security: Security,
    symbol: ExchangeSymbol,
    *,
    today: date,
    stats: UniverseLoadStats,
) -> None:
    """Insert a one-day closed ticker interval as a resolution anchor.

    Used only for brand-new delisted securities where we have no real
    trading window to record. The interval ``[today - 1 day, today)``
    satisfies the ``valid_to > valid_from`` CHECK and the GIST exclusion
    constraint while leaving a row that future passes can find.
    """
    yesterday = today - _ONE_DAY
    session.add(
        SecurityTicker(
            security_id=security.security_id,
            ticker=symbol.code,
            valid_from=yesterday,
            valid_to=today,
        )
    )
    stats.tickers_inserted += 1


def _close_active_ticker(
    session: Session,
    security: Security,
    *,
    ticker: str,
    today: date,
    stats: UniverseLoadStats,
) -> None:
    open_row = session.scalars(
        sa.select(SecurityTicker)
        .where(SecurityTicker.security_id == security.security_id)
        .where(SecurityTicker.ticker == ticker)
        .where(SecurityTicker.valid_to.is_(None))
    ).one_or_none()
    if open_row is None:
        return
    # Avoid violating the CHECK ``valid_to > valid_from`` if the open
    # interval was just inserted with valid_from=today.
    open_row.valid_to = max(today, open_row.valid_from + _ONE_DAY)
    stats.tickers_closed += 1


def _other_open_ticker_codes(
    session: Session,
    *,
    security_id: int,
    excluding_ticker: str,
) -> list[str]:
    """Tickers still open on this security, excluding ``excluding_ticker``.

    Used to detect a rebrand: if the matched security has another
    ticker with ``valid_to IS NULL`` we treat the delisted-slice row
    as a ticker change rather than a real delisting.
    """
    rows = session.scalars(
        sa.select(SecurityTicker.ticker)
        .where(SecurityTicker.security_id == security_id)
        .where(SecurityTicker.ticker != excluding_ticker)
        .where(SecurityTicker.valid_to.is_(None))
        .order_by(SecurityTicker.ticker)
    ).all()
    return list(rows)


def _record_ticker_change(
    session: Session,
    *,
    security_id: int,
    old_ticker: str,
    new_tickers: list[str],
    today: date,
) -> bool:
    """Insert a ``ticker_change`` corporate-action row if not already
    present for this security on ``today``. Returns True iff inserted.

    The existence check keys on ``(security_id, action_type,
    effective_date)``: re-running the universe loader on the same
    snapshot must be a no-op.
    """
    existing = session.scalar(
        sa.select(sa.func.count())
        .select_from(CorporateAction)
        .where(CorporateAction.security_id == security_id)
        .where(CorporateAction.action_type == CorporateActionType.ticker_change.value)
        .where(CorporateAction.effective_date == today)
    )
    if existing:
        return False
    session.add(
        CorporateAction(
            security_id=security_id,
            action_type=CorporateActionType.ticker_change.value,
            effective_date=today,
            knowable_date=today,
            payload={"old_ticker": old_ticker, "new_tickers": new_tickers},
            source="eodhd",
        )
    )
    return True


__all__ = [
    "ALLOWED_EXCHANGES",
    "ALLOWED_TYPES",
    "UniverseLoadStats",
    "filter_symbols",
    "load_universe",
]
