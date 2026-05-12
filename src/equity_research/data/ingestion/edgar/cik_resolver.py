"""Resolve our EODHD-loaded securities to SEC CIK numbers.

The EDGAR loader (see :mod:`equity_research.data.ingestion.edgar.loader`)
identifies issuers by CIK. None of our 23k ``securities`` rows ship with
a CIK populated, so running the loader as-is would create a separate
``Security`` row per CIK instead of enriching the existing rows. This
module bridges that gap.

Strategy
--------

1. Pull SEC's ``company_tickers_exchange.json`` once. It lists ~10k
   currently-reporting US issuers indexed by ticker (dash-form, matches
   EODHD). Cache the payload on disk; callers re-fetch with
   ``force_refresh=True`` when they want a fresh snapshot.
2. Build :class:`SecRegistry` — a ticker -> CIK index. Tickers are
   normalised to upper-case and dot/dash converted (BRK.B -> BRK-B).
3. For each scoped security, :class:`CikResolver` tries (in order):
   override file, current ticker, any historical ticker. Securities
   with a non-null ``delisting_date`` are *not* matched by ticker
   (the ticker may have been re-assigned to another issuer); they
   must come from the override file.

Out of scope (deferred)
-----------------------

* Fuzzy name-matching against ``cik-lookup-data.txt`` for delisted
  issuers. That file is name-only (~1M lines, no tickers), and
  reliable name normalisation is hard. The override file handles
  delisted edge-cases for now.
* Bitemporal CIK tracking. ``Security.cik`` is a single column; a
  CIK that genuinely changes over time is not modelled. Rare enough
  in practice that the simpler shape pays off.
"""

from __future__ import annotations

import csv
import enum
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from equity_research.config import get_settings
from equity_research.logging import get_logger

_log = get_logger(__name__)

# SEC publishes the file at this stable URL. The endpoint is whitelisted
# under the standard EDGAR fair-access policy (UA header required) but
# is *not* rate-limited the same way as the per-CIK endpoints.
_SEC_TICKER_EXCHANGE_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
_SEC_TICKER_CACHE_FILENAME = "company_tickers_exchange.json"

# Exchanges in the SEC file we accept as "domestic primary listing".
# OTC, Pink, etc. are intentionally excluded — they overlap with low-
# liquidity names that fall outside the universe rules anyway.
_DOMESTIC_EXCHANGES: frozenset[str] = frozenset(
    {"Nasdaq", "NYSE", "NYSE Arca", "NYSE American", "CBOE"}
)


class Source(enum.StrEnum):
    """Why a resolution succeeded (or didn't)."""

    OVERRIDE = "override"
    CURRENT_TICKER = "current_ticker"
    HISTORICAL_TICKER = "historical_ticker"
    NOT_FOUND = "not_found"
    AMBIGUOUS = "ambiguous"
    DELISTED_NO_OVERRIDE = "delisted_no_override"


@dataclass(frozen=True, slots=True)
class CikResolution:
    """One security_id -> CIK decision, with provenance.

    ``cik`` is ``None`` iff resolution failed. ``source`` distinguishes
    success modes (override / ticker match) from failure modes
    (not_found / ambiguous / delisted_no_override) so the coverage
    report can group by reason.
    """

    security_id: int
    cik: int | None
    source: Source
    matched_ticker: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class SecRegistry:
    """In-memory ticker -> CIK index built from SEC's exchange file.

    The constructor is :meth:`from_payload`. Tests build registries
    from small dicts; the production path goes through
    :func:`fetch_sec_ticker_registry`.
    """

    by_ticker: dict[str, int]

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> SecRegistry:
        """Parse the SEC ``company_tickers_exchange.json`` shape.

        Rows whose ``exchange`` is not in :data:`_DOMESTIC_EXCHANGES`
        are skipped — they're OTC / pink-sheet listings that we
        don't trade.
        """
        fields = payload.get("fields") or []
        try:
            cik_idx = fields.index("cik")
            ticker_idx = fields.index("ticker")
            exchange_idx = fields.index("exchange")
        except ValueError as exc:
            raise ValueError(f"SEC payload missing expected fields: {fields!r}") from exc

        by_ticker: dict[str, int] = {}
        for row in payload.get("data") or []:
            if len(row) <= max(cik_idx, ticker_idx, exchange_idx):
                continue
            cik = row[cik_idx]
            ticker = row[ticker_idx]
            exchange = row[exchange_idx]
            if not isinstance(cik, int) or not isinstance(ticker, str):
                continue
            if exchange not in _DOMESTIC_EXCHANGES:
                continue
            normalised = _normalise_ticker(ticker)
            # Collisions: SEC lists multi-class issuers with distinct
            # tickers (BRK-A vs BRK-B) but the same CIK; that's fine
            # because the dict key is the ticker. A genuine collision
            # (same ticker, different CIKs) would mean SEC published
            # something inconsistent — last-write-wins, log a warning.
            existing = by_ticker.get(normalised)
            if existing is not None and existing != cik:
                _log.warning(
                    "cik_resolver.ticker_collision",
                    ticker=normalised,
                    existing_cik=existing,
                    new_cik=cik,
                )
            by_ticker[normalised] = cik
        return cls(by_ticker=by_ticker)


def _normalise_ticker(raw: str) -> str:
    """Upper-case + dot-to-dash. EODHD already uses dash form; SEC does
    too in this file, but normalising defensively costs nothing."""
    return raw.strip().upper().replace(".", "-")


@dataclass(frozen=True, slots=True)
class SecurityIdentifiers:
    """Inputs the resolver needs about one security.

    ``current_tickers`` is the open-ended (valid_to IS NULL) set;
    ``historical_tickers`` is anything that has been retired. Both are
    normalised by the caller before reaching the resolver.
    """

    security_id: int
    current_tickers: tuple[str, ...]
    historical_tickers: tuple[str, ...]
    delisting_date: date | None


class CikResolver:
    """Match :class:`SecurityIdentifiers` to a CIK via registry + overrides.

    Construction is cheap (just bindings); the heavy work (fetching the
    SEC file, querying the DB for tickers) is the caller's. This makes
    the resolver trivially unit-testable.
    """

    def __init__(
        self,
        registry: SecRegistry,
        overrides: dict[int, int],
    ) -> None:
        self._registry = registry
        self._overrides = dict(overrides)

    def resolve(self, sec: SecurityIdentifiers) -> CikResolution:
        # Override file wins, regardless of delisting / ticker state.
        # Used for delisted issuers and any case where automatic matching
        # would pick the wrong CIK.
        override_cik = self._overrides.get(sec.security_id)
        if override_cik is not None:
            return CikResolution(
                security_id=sec.security_id,
                cik=int(override_cik),
                source=Source.OVERRIDE,
            )

        # Delisted security with no override: refuse to match by ticker.
        # SEC's ticker file is *current-state*; if a ticker was reused by
        # a different issuer after the delisting, automatic match would
        # silently link the wrong CIK.
        if sec.delisting_date is not None:
            return CikResolution(
                security_id=sec.security_id,
                cik=None,
                source=Source.DELISTED_NO_OVERRIDE,
                note=f"delisted {sec.delisting_date.isoformat()}; add an override row",
            )

        # Current ticker first — typical case for a live issuer.
        for ticker in sec.current_tickers:
            cik = self._registry.by_ticker.get(_normalise_ticker(ticker))
            if cik is not None:
                return CikResolution(
                    security_id=sec.security_id,
                    cik=cik,
                    source=Source.CURRENT_TICKER,
                    matched_ticker=_normalise_ticker(ticker),
                )

        # Historical ticker fallback — covers rebrands the loader did
        # not pick up (e.g., FB -> META, FCAU -> STLA).
        for ticker in sec.historical_tickers:
            cik = self._registry.by_ticker.get(_normalise_ticker(ticker))
            if cik is not None:
                return CikResolution(
                    security_id=sec.security_id,
                    cik=cik,
                    source=Source.HISTORICAL_TICKER,
                    matched_ticker=_normalise_ticker(ticker),
                )

        return CikResolution(
            security_id=sec.security_id,
            cik=None,
            source=Source.NOT_FOUND,
            note="no current or historical ticker matched the SEC registry",
        )


# ----- IO helpers --------------------------------------------------------


def fetch_sec_ticker_registry(
    *,
    cache_dir: Path | None = None,
    force_refresh: bool = False,
    transport: httpx.BaseTransport | None = None,
) -> SecRegistry:
    """Pull the SEC ticker-exchange file, with disk cache.

    Caches at ``{settings.parquet_dir.parent}/raw/sec/...`` so the
    file sits alongside the EDGAR per-CIK cache. The cache key is
    just the filename — there is no TTL — callers re-fetch with
    ``force_refresh=True`` when they want a fresh snapshot.
    """
    settings = get_settings()
    if cache_dir is None:
        cache_dir = Path(settings.parquet_dir).parent / "raw" / "sec"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / _SEC_TICKER_CACHE_FILENAME

    if cache_path.exists() and not force_refresh:
        _log.debug("cik_resolver.cache_hit", path=str(cache_path))
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        _log.info("cik_resolver.fetch", url=_SEC_TICKER_EXCHANGE_URL)
        headers = {"User-Agent": settings.edgar_user_agent}
        with httpx.Client(timeout=httpx.Timeout(60.0), transport=transport) as client:
            response = client.get(_SEC_TICKER_EXCHANGE_URL, headers=headers)
            response.raise_for_status()
            payload = response.json()
        tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(cache_path)

    return SecRegistry.from_payload(payload)


def load_overrides(path: Path) -> dict[int, int]:
    """Parse a 2-column ``security_id,cik`` CSV (with header).

    Extra columns (e.g. ``note``) are tolerated and ignored. Empty or
    malformed rows are skipped with a warning rather than aborting the
    whole resolver run.
    """
    if not path.exists():
        _log.debug("cik_resolver.overrides.missing", path=str(path))
        return {}
    out: dict[int, int] = {}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row_no, row in enumerate(reader, start=2):  # row 1 is header
            sid_raw = (row.get("security_id") or "").strip()
            cik_raw = (row.get("cik") or "").strip()
            if not sid_raw or not cik_raw:
                continue
            try:
                sid = int(sid_raw)
                cik = int(cik_raw)
            except ValueError:
                _log.warning(
                    "cik_resolver.overrides.bad_row",
                    path=str(path),
                    row=row_no,
                    raw=row,
                )
                continue
            out[sid] = cik
    _log.info("cik_resolver.overrides.loaded", path=str(path), count=len(out))
    return out


__all__ = [
    "CikResolution",
    "CikResolver",
    "SecRegistry",
    "SecurityIdentifiers",
    "Source",
    "fetch_sec_ticker_registry",
    "load_overrides",
]
