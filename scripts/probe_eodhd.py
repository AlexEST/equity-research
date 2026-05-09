"""One-shot exploratory probe for EODHD's REST API.

Run once to lock down the actual response shape on the user's plan
(All World Extended), then either delete or keep as a dev tool.
The script does NOT log the API key; it only reads it from
``Settings.eodhd_api_key`` so the caller's ``.env`` stays the only
authoritative source.

Usage::

    uv run python -m scripts.probe_eodhd

The probe touches the endpoints we expect to use in step 4:

* ``GET /eod/AAPL.US`` — daily OHLCV with adjusted_close, last 5 sessions.
* ``GET /splits/AAPL.US`` — historical splits.
* ``GET /div/AAPL.US`` — historical dividends.
* ``GET /exchange-symbol-list/US`` — full ticker list including delisted
  (only print the count + 2 sample rows; this list is large).
* ``GET /eod-bulk-last-day/US`` — bulk daily for the entire US exchange
  (only print the count + 2 sample rows; this list is large).
* ``GET /fundamentals/AAPL.US`` — for cross-validation against EDGAR.
  Only top-level keys + a couple of nested keys are printed; full payload
  is enormous.

Each response is printed with a header so the developer can read the
shape and feed it to the parser implementation. Errors (auth, 404,
quota) are printed verbatim so the caller can diagnose without
trial-and-error.

The script is *intentionally* not part of the test suite — it spends
real API quota and is a one-time discovery aid.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import httpx

from equity_research.config import get_settings

_PRINT_BUDGET = 1500


def _truncated(value: Any) -> str:
    text = json.dumps(value, indent=2, default=str)
    if len(text) > _PRINT_BUDGET:
        return text[:_PRINT_BUDGET] + f"\n... <truncated, total {len(text)} chars>"
    return text


def _probe(client: httpx.Client, path: str, params: dict[str, str | int]) -> None:
    """Fire one request, pretty-print the response shape (or error)."""
    print(f"\n=== GET {path} ===")
    print(f"params: {json.dumps({k: v for k, v in params.items() if k != 'api_token'})}")
    try:
        resp = client.get(path, params=params)
    except httpx.HTTPError as exc:
        print(f"HTTP error: {exc!r}")
        return

    print(f"status: {resp.status_code}")
    print(f"content-type: {resp.headers.get('content-type')}")
    quota_used = resp.headers.get("x-apiresult-used")
    quota_left = resp.headers.get("x-ratelimit-remaining")
    if quota_used or quota_left:
        print(f"quota used={quota_used}, remaining={quota_left}")

    body = resp.text
    try:
        parsed = resp.json()
    except json.JSONDecodeError:
        print(f"non-json body (first 500 chars): {body[:500]}")
        return

    if isinstance(parsed, list):
        print(f"top-level: list[{len(parsed)}]; first 2 items:")
        print(_truncated(parsed[:2]))
    elif isinstance(parsed, dict):
        print(f"top-level keys: {list(parsed.keys())}")
        print(_truncated(parsed))
    else:
        print(f"top-level: {type(parsed).__name__}")
        print(_truncated(parsed))


def main() -> int:
    settings = get_settings()
    if not settings.eodhd_api_key:
        print("EODHD_API_KEY is empty. Set it in .env first.", file=sys.stderr)
        return 2

    base_params = {"api_token": settings.eodhd_api_key, "fmt": "json"}

    client = httpx.Client(
        base_url=settings.eodhd_base_url,
        params=base_params,
        timeout=httpx.Timeout(30.0, connect=10.0),
    )

    try:
        _probe(client, "/eod/AAPL.US", {"period": "d", "from": "2026-04-01"})
        _probe(client, "/splits/AAPL.US", {})
        _probe(client, "/div/AAPL.US", {"from": "2020-01-01"})
        _probe(client, "/exchange-symbol-list/US", {"delisted": 1})
        _probe(client, "/eod-bulk-last-day/US", {})
        _probe(client, "/fundamentals/AAPL.US", {})
    finally:
        client.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
