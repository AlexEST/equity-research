"""Rate-limited HTTP client for SEC EDGAR.

The two endpoints we actually call:

* ``GET /submissions/CIK{cik:010d}.json`` — entity name, current tickers,
  exchanges, and a paged list of recent filings.
* ``GET /api/xbrl/companyfacts/CIK{cik:010d}.json`` — every reported
  us-gaap concept across the issuer's history (incl. restatements).

Both are cached to disk. The cache layout is::

    {edgar_cache_dir}/submissions/CIK0000320193.json
    {edgar_cache_dir}/companyfacts/CIK0000320193.json

A request is served from cache iff (a) the file exists and (b) the caller
did not pass ``force_refresh=True``. There is no TTL: callers explicitly
re-fetch when they want a fresh snapshot. The rationale is that EDGAR
data is append-only at the (period_end, filing_date) level; refreshing is
deliberate, not automatic.

The rate limiter is a token bucket with ``capacity == rate`` (i.e. one
second of burst). Acquisition blocks the calling thread; for the sync use
case (single-process bulk ingestion) this is the simplest correct
behaviour.
"""

from __future__ import annotations

import http
import json
import threading
import time
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import httpx

from equity_research.config import Settings, get_settings
from equity_research.logging import get_logger

_log = get_logger(__name__)

# HTTP statuses we want to react to specifically. Anything outside these
# branches (and not a network error) is treated as a hard failure.
_STATUS_OK = http.HTTPStatus.OK
_STATUS_NOT_FOUND = http.HTTPStatus.NOT_FOUND
_RETRYABLE_STATUSES: frozenset[int] = frozenset(
    {
        http.HTTPStatus.TOO_MANY_REQUESTS,
        http.HTTPStatus.INTERNAL_SERVER_ERROR,
        http.HTTPStatus.BAD_GATEWAY,
        http.HTTPStatus.SERVICE_UNAVAILABLE,
        http.HTTPStatus.GATEWAY_TIMEOUT,
    }
)


class EdgarHTTPError(RuntimeError):
    """Raised when an EDGAR request fails after all retries.

    Wraps the originating :class:`httpx.HTTPError` (if any) and carries the
    URL and final status code for log triage.
    """

    def __init__(self, url: str, status_code: int | None, message: str) -> None:
        super().__init__(f"{message} (url={url}, status={status_code})")
        self.url = url
        self.status_code = status_code


class RateLimiter:
    """Thread-safe token bucket.

    ``rate`` tokens replenish per second up to ``capacity`` tokens. Each
    :meth:`acquire` consumes one token, blocking until one is available.

    The implementation favours correctness under contention over throughput:
    we hold a single :class:`threading.Lock` for the whole accounting step
    and ``time.sleep`` outside of it. Sub-millisecond drift from the sleep
    granularity is acceptable for an 8 rps budget.
    """

    def __init__(self, rate: float, capacity: float | None = None) -> None:
        if rate <= 0:
            raise ValueError(f"rate must be positive, got {rate!r}")
        self._rate = rate
        self._capacity = capacity if capacity is not None else rate
        self._tokens = self._capacity
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._last
                self._last = now
                self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                # Sleep just long enough for one token to mature.
                deficit = 1.0 - self._tokens
                wait = deficit / self._rate
            time.sleep(wait)


class EdgarClient:
    """Synchronous EDGAR HTTP client with rate limiting and on-disk cache.

    Use as a context manager so the underlying :class:`httpx.Client` is
    released::

        with EdgarClient() as client:
            facts = client.fetch_company_facts(cik=320193)
    """

    SUBMISSIONS_PATH = "/submissions/CIK{cik:010d}.json"
    COMPANY_FACTS_PATH = "/api/xbrl/companyfacts/CIK{cik:010d}.json"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        s = settings or get_settings()
        self._base_url = s.edgar_base_url
        self._cache_dir = Path(s.edgar_cache_dir)
        self._limiter = RateLimiter(rate=s.edgar_rate_limit_per_second)
        self._client = httpx.Client(
            base_url=self._base_url,
            headers={
                "User-Agent": s.edgar_user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Host": _strip_scheme(s.edgar_base_url),
            },
            timeout=httpx.Timeout(30.0, connect=10.0),
            transport=transport,
            follow_redirects=False,
        )

    # ----- context manager -----

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    # ----- public API -----

    def fetch_submissions(self, cik: int, *, force_refresh: bool = False) -> dict[str, Any]:
        """Return the parsed ``/submissions/CIK{cik}.json`` payload."""
        return self._fetch_json(
            path=self.SUBMISSIONS_PATH.format(cik=cik),
            cache_path=self._cache_path("submissions", cik),
            force_refresh=force_refresh,
        )

    def fetch_company_facts(self, cik: int, *, force_refresh: bool = False) -> dict[str, Any]:
        """Return the parsed ``/api/xbrl/companyfacts/CIK{cik}.json`` payload."""
        return self._fetch_json(
            path=self.COMPANY_FACTS_PATH.format(cik=cik),
            cache_path=self._cache_path("companyfacts", cik),
            force_refresh=force_refresh,
        )

    # ----- internals -----

    def _cache_path(self, kind: str, cik: int) -> Path:
        return self._cache_dir / kind / f"CIK{cik:010d}.json"

    def _fetch_json(
        self,
        *,
        path: str,
        cache_path: Path,
        force_refresh: bool,
    ) -> dict[str, Any]:
        if cache_path.exists() and not force_refresh:
            _log.debug("edgar.cache_hit", path=path, cache=str(cache_path))
            with cache_path.open("rb") as fh:
                return json.load(fh)  # type: ignore[no-any-return]

        body = self._get_with_retries(path)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: tmp file + rename so a crash mid-write never leaves a
        # partial JSON in cache that a later run would treat as authoritative.
        tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
        tmp.write_bytes(body)
        tmp.replace(cache_path)
        return json.loads(body)  # type: ignore[no-any-return]

    def _get_with_retries(self, path: str, *, attempts: int = 4) -> bytes:
        """GET ``path`` with exponential backoff on 429/5xx and network errors.

        Returns the raw response bytes (not decoded JSON) so the caller can
        write them to cache verbatim before re-parsing.
        """
        backoff = 1.0
        last_exc: Exception | None = None
        last_status: int | None = None
        for attempt in range(1, attempts + 1):
            self._limiter.acquire()
            try:
                resp = self._client.get(path)
            except httpx.HTTPError as exc:
                last_exc = exc
                _log.warning(
                    "edgar.http_error",
                    path=path,
                    attempt=attempt,
                    error=str(exc),
                )
                time.sleep(backoff)
                backoff *= 2
                continue

            last_status = resp.status_code
            if resp.status_code == _STATUS_OK:
                return resp.content
            if resp.status_code == _STATUS_NOT_FOUND:
                # 404 is a permanent "no such CIK" — don't waste retries.
                raise EdgarHTTPError(path, _STATUS_NOT_FOUND, "EDGAR resource not found")
            if resp.status_code in _RETRYABLE_STATUSES:
                _log.warning(
                    "edgar.retryable_status",
                    path=path,
                    attempt=attempt,
                    status=resp.status_code,
                )
                time.sleep(backoff)
                backoff *= 2
                continue
            raise EdgarHTTPError(path, resp.status_code, "Unexpected EDGAR response")

        raise EdgarHTTPError(
            path,
            last_status,
            f"EDGAR request failed after {attempts} attempts: {last_exc}",
        )


def _strip_scheme(url: str) -> str:
    """``https://data.sec.gov`` → ``data.sec.gov`` (for the Host header)."""
    return url.split("://", 1)[-1].rstrip("/")
