"""Rate-limited HTTP client for EODHD.

The endpoints we actually call (per-tier evidence in
``memory/reference_eodhd_api.md``):

* ``GET /eod/{TICKER}.{EXCHANGE}`` — daily OHLCV with adjusted_close.
* ``GET /splits/{TICKER}.{EXCHANGE}`` — historical splits.
* ``GET /div/{TICKER}.{EXCHANGE}`` — historical dividends.
* ``GET /exchange-symbol-list/{EXCHANGE_GROUP}`` — ticker list, active
  or delisted depending on the ``delisted`` flag.
* ``GET /eod-bulk-last-day/{EXCHANGE_GROUP}`` — last-day bars in one call.

All responses are cached to disk under ``Settings.eodhd_cache_dir``. A
request is served from cache iff the file exists and the caller did not
pass ``force_refresh=True``. Cache writes are atomic (tmp + rename) so a
crash mid-write never leaves a partial JSON that a later run would
treat as authoritative.

The rate limiter is a token bucket with ``capacity == rate`` (one
second of burst). EODHD's documented per-minute cap on the All World
Extended plan is 1000 req/min ≈ 16.6 rps; we set the default below
that (12 rps) to absorb retries.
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

_STATUS_OK = http.HTTPStatus.OK
_STATUS_NOT_FOUND = http.HTTPStatus.NOT_FOUND
_STATUS_FORBIDDEN = http.HTTPStatus.FORBIDDEN
_RETRYABLE_STATUSES: frozenset[int] = frozenset(
    {
        http.HTTPStatus.TOO_MANY_REQUESTS,
        http.HTTPStatus.INTERNAL_SERVER_ERROR,
        http.HTTPStatus.BAD_GATEWAY,
        http.HTTPStatus.SERVICE_UNAVAILABLE,
        http.HTTPStatus.GATEWAY_TIMEOUT,
    }
)


class EodhdHTTPError(RuntimeError):
    """Raised when an EODHD request fails after all retries.

    Wraps the originating :class:`httpx.HTTPError` (if any) and carries
    the URL and final status code for log triage.
    """

    def __init__(self, url: str, status_code: int | None, message: str) -> None:
        super().__init__(f"{message} (url={url}, status={status_code})")
        self.url = url
        self.status_code = status_code


class RateLimiter:
    """Thread-safe token bucket. Local copy of the EDGAR-side limiter.

    Kept duplicated rather than extracted to a shared helper because the
    two clients have different rates and the class is small; extracting
    later is trivial if a third vendor lands.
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
                deficit = 1.0 - self._tokens
                wait = deficit / self._rate
            time.sleep(wait)


class EodhdClient:
    """Synchronous EODHD HTTP client with rate limiting and on-disk cache.

    Use as a context manager so the underlying :class:`httpx.Client` is
    released::

        with EodhdClient() as client:
            symbols = client.fetch_exchange_symbols("US", delisted=False)
    """

    EOD_PATH = "/eod/{ticker}.{exchange}"
    SPLITS_PATH = "/splits/{ticker}.{exchange}"
    DIV_PATH = "/div/{ticker}.{exchange}"
    EXCHANGE_SYMBOL_LIST_PATH = "/exchange-symbol-list/{exchange_group}"
    BULK_LAST_DAY_PATH = "/eod-bulk-last-day/{exchange_group}"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        s = settings or get_settings()
        if not s.eodhd_api_key:
            raise ValueError("Settings.eodhd_api_key is empty; set EODHD_API_KEY in .env")
        self._api_key = s.eodhd_api_key
        self._base_url = s.eodhd_base_url
        self._cache_dir = Path(s.eodhd_cache_dir)
        self._limiter = RateLimiter(rate=s.eodhd_rate_limit_per_second)
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=httpx.Timeout(60.0, connect=10.0),
            transport=transport,
            follow_redirects=False,
            headers={"Accept-Encoding": "gzip, deflate"},
        )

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

    def fetch_exchange_symbols(
        self,
        exchange_group: str,
        *,
        delisted: bool,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch all symbols for an exchange group (e.g. ``"US"``).

        ``delisted=False`` returns currently-listed symbols only;
        ``delisted=True`` returns the delisted set (per EODHD's
        documented semantics, the two sets are disjoint and a full
        survivorship-free universe needs both calls).
        """
        path = self.EXCHANGE_SYMBOL_LIST_PATH.format(exchange_group=exchange_group)
        cache_path = (
            self._cache_dir
            / "exchange_symbols"
            / (f"{exchange_group}_delisted.json" if delisted else f"{exchange_group}_active.json")
        )
        return self._fetch_json_list(
            path=path,
            params={"delisted": 1 if delisted else 0},
            cache_path=cache_path,
            force_refresh=force_refresh,
        )

    def fetch_eod(
        self,
        ticker: str,
        exchange: str,
        *,
        from_date: str | None = None,
        to_date: str | None = None,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch daily OHLCV for one ``ticker.exchange``.

        Date strings are ISO ``YYYY-MM-DD``. Cache key includes the date
        window so different windows do not collide; callers backfilling
        a fresh full history should use a single canonical window
        (e.g. ``from_date="1990-01-01"``) to keep the cache compact.
        """
        path = self.EOD_PATH.format(ticker=ticker, exchange=exchange)
        params: dict[str, Any] = {"period": "d"}
        if from_date is not None:
            params["from"] = from_date
        if to_date is not None:
            params["to"] = to_date
        cache_name = f"{ticker}.{exchange}_{from_date or 'all'}_{to_date or 'now'}.json"
        cache_path = self._cache_dir / "eod" / cache_name
        return self._fetch_json_list(
            path=path,
            params=params,
            cache_path=cache_path,
            force_refresh=force_refresh,
        )

    def fetch_splits(
        self,
        ticker: str,
        exchange: str,
        *,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch the full split history for ``ticker.exchange``."""
        path = self.SPLITS_PATH.format(ticker=ticker, exchange=exchange)
        cache_path = self._cache_dir / "splits" / f"{ticker}.{exchange}.json"
        return self._fetch_json_list(
            path=path,
            params={},
            cache_path=cache_path,
            force_refresh=force_refresh,
        )

    def fetch_dividends(
        self,
        ticker: str,
        exchange: str,
        *,
        from_date: str | None = None,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch the dividend history for ``ticker.exchange``."""
        path = self.DIV_PATH.format(ticker=ticker, exchange=exchange)
        params: dict[str, Any] = {}
        if from_date is not None:
            params["from"] = from_date
        cache_path = self._cache_dir / "div" / f"{ticker}.{exchange}_{from_date or 'all'}.json"
        return self._fetch_json_list(
            path=path,
            params=params,
            cache_path=cache_path,
            force_refresh=force_refresh,
        )

    def fetch_bulk_last_day(
        self,
        exchange_group: str,
        *,
        date: str | None = None,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch the last trading day's bars for an entire exchange group.

        ``date`` (ISO ``YYYY-MM-DD``) lets the caller pin a specific
        session for backfill of a missed day; default is the latest.
        """
        path = self.BULK_LAST_DAY_PATH.format(exchange_group=exchange_group)
        params: dict[str, Any] = {}
        if date is not None:
            params["date"] = date
        cache_path = self._cache_dir / "bulk" / f"{exchange_group}_{date or 'latest'}.json"
        return self._fetch_json_list(
            path=path,
            params=params,
            cache_path=cache_path,
            force_refresh=force_refresh,
        )

    # ----- internals -----

    def _fetch_json_list(
        self,
        *,
        path: str,
        params: dict[str, Any],
        cache_path: Path,
        force_refresh: bool,
    ) -> list[dict[str, Any]]:
        if cache_path.exists() and not force_refresh:
            _log.debug("eodhd.cache_hit", path=path, cache=str(cache_path))
            with cache_path.open("rb") as fh:
                payload = json.load(fh)
            if not isinstance(payload, list):
                raise EodhdHTTPError(path, None, "cached payload is not a list")
            return payload

        body = self._get_with_retries(path, params=params)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
        tmp.write_bytes(body)
        tmp.replace(cache_path)
        parsed = json.loads(body)
        if not isinstance(parsed, list):
            raise EodhdHTTPError(path, None, "API returned non-list payload")
        return parsed

    def _get_with_retries(
        self,
        path: str,
        *,
        params: dict[str, Any],
        attempts: int = 4,
    ) -> bytes:
        backoff = 1.0
        last_exc: Exception | None = None
        last_status: int | None = None
        # api_token is added per-request rather than via httpx.Client(params=...)
        # so it never appears in cache_key derivations or log lines.
        full_params = {**params, "api_token": self._api_key, "fmt": "json"}
        for attempt in range(1, attempts + 1):
            self._limiter.acquire()
            try:
                resp = self._client.get(path, params=full_params)
            except httpx.HTTPError as exc:
                last_exc = exc
                _log.warning(
                    "eodhd.http_error",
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
                raise EodhdHTTPError(path, _STATUS_NOT_FOUND, "EODHD resource not found")
            if resp.status_code == _STATUS_FORBIDDEN:
                # 403 means the endpoint is not in the user's plan
                # (e.g. /fundamentals on All World Extended). Don't retry.
                raise EodhdHTTPError(path, _STATUS_FORBIDDEN, "EODHD endpoint forbidden on plan")
            if resp.status_code in _RETRYABLE_STATUSES:
                _log.warning(
                    "eodhd.retryable_status",
                    path=path,
                    attempt=attempt,
                    status=resp.status_code,
                )
                time.sleep(backoff)
                backoff *= 2
                continue
            raise EodhdHTTPError(path, resp.status_code, "Unexpected EODHD response")

        raise EodhdHTTPError(
            path,
            last_status,
            f"EODHD request failed after {attempts} attempts: {last_exc}",
        )
