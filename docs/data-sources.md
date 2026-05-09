# Data sources

This document records the vendor-selection decision for the data layer
and the contract each vendor is expected to fulfil. The table is the
load-bearing summary; the sections below capture the *why*.

| Domain | Primary vendor | Plan | Notes |
| ------ | -------------- | ---- | ----- |
| Daily prices, splits, dividends, universe (incl. delisted) | **EODHD** ("EOD Historical Data") | All World Extended (€29.99/mo) | Self-recompute adjusted close from raw + CA history. |
| US equity fundamentals (filings) | **SEC EDGAR** | free, public | Direct from `data.sec.gov` per [the EDGAR fair-access policy](https://www.sec.gov/os/accessing-edgar-data). |
| Intraday prices | EODHD (deferred) | All World Extended (already includes) | Not integrated until daily-frequency research is solid. |

## Why EODHD over Finazon

Finazon was the originally-planned price vendor. A live probe on
2026-05-09 found two blockers:

* The `us_stocks_essential` dataset returns only raw OHLCV
  (`{t,o,h,l,c,v}`) — no `adjusted_close`, no `vwap`.
* The `/splits` and `/dividends` REST endpoints do not exist
  (`ENDPOINT_NOT_FOUND`).

Without adjusted_close or split/dividend endpoints, corporate-action
handling would have to fall back to a noisy heuristic (price-gap +
volume). Switching vendors was cleaner than degrading the design.

EODHD's All World Extended plan ships the missing pieces directly
(`/splits`, `/div`, plus `adjusted_close` on `/eod`) and adds two
properties Finazon never offered:

* **Survivorship-bias-free universe** via
  `GET /exchange-symbol-list/{EXCHANGE_GROUP}?delisted=1` — including
  delisted issuers, which is essential for backtests that don't want
  to retroactively prune losers.
* **Bulk daily endpoint** (`/eod-bulk-last-day/{EXCHANGE_GROUP}`) —
  one API call returns the latest-day bars for the entire exchange,
  which makes incremental daily updates cheap.

## Why SEC EDGAR for fundamentals

EODHD does ship a `/fundamentals/{TICKER}.{EXCHANGE}` endpoint, but on
the All World Extended plan it returns `403 Forbidden` (it's a separate
add-on). EDGAR is free, authoritative, and ships the same XBRL facts
that drive the entire US filings ecosystem. We already have a working
pipeline against it (step 3), and the bitemporal `(period_end,
filing_date)` model in `docs/schema.md` is built around its
companyfacts shape.

The cross-validation step originally intended to compare EODHD's
market cap against EDGAR's was reframed (per user directive
2026-05-09) as an **EDGAR-internal sanity check**: filing-date close
(from EODHD) × EDGAR shares-outstanding ≈ market cap derived from
either source. Both legs would use EDGAR shares anyway, so this catches
join bugs in our own code rather than vendor-vs-vendor disagreement.

## Why we recompute adjusted_close ourselves

EODHD's `/eod` ships an `adjusted_close` column that we deliberately
do **not** trust for backtests. The reasons:

1. **Reproducibility.** The vendor's adjustment factor is whatever was
   correct at the moment of the last vendor refresh. If they discover
   a missed split next week and re-adjust, the same query against the
   same `(security, date)` returns a different number. Recomputing
   from raw OHLCV + our own bitemporal CA history gives us a
   rerun-stable answer pinned to a knowable cutoff.
2. **Audit trail.** The CA history that feeds the adjustment is in
   our `corporate_actions` table; an adjusted price disagreement
   becomes a row-level diff against the inputs, not a vendor mystery.
3. **Bitemporal correctness.** "What did we think the adjusted close
   was on 2024-06-15, given only the splits/dividends knowable on
   2024-06-15?" is a query our recomputation supports natively. The
   vendor's pre-adjusted column does not.

EODHD's `adjusted_close` is still pulled and stored for one purpose:
**cross-validation**. After a backfill, we expect our recomputed
adjusted close to match EODHD's to within rounding for any
`(security_id, date)` whose CA history is stable. A mismatch is a
data-quality flag, not necessarily a bug — but always worth a look.

## Endpoints used (EODHD)

Per the empirical probe captured in
`memory/reference_eodhd_api.md`. All endpoints take
`?api_token=<KEY>` as a query parameter.

| Endpoint | Use | Slice |
| -------- | --- | ----- |
| `GET /exchange-symbol-list/{GROUP}?delisted=0` | Active US tickers | 4a |
| `GET /exchange-symbol-list/{GROUP}?delisted=1` | Delisted US tickers | 4a |
| `GET /eod/{TICKER}.{EX}?period=d` | Per-ticker daily OHLCV | 4b |
| `GET /splits/{TICKER}.{EX}` | Per-ticker split history | 4b |
| `GET /div/{TICKER}.{EX}` | Per-ticker dividend history | 4b |
| `GET /eod-bulk-last-day/{GROUP}` | Latest-day bars for whole exchange | 4c |

Endpoints not used: `/fundamentals/{TICKER}.{EX}` (403 on plan), the
WebSocket streaming endpoints (no real-time use case), and the
intraday endpoints (deferred).

## Quota & rate-limit math

* **Per-minute cap:** 1000 req/min on All World Extended; we set the
  client default to 12 rps (≈ 720/min) to leave headroom for retries.
* **Daily cap:** ~100k req/day (read from the `X-RateLimit-Remaining`
  header — the per-minute counter is what the response exposes; the
  daily counter is observed externally on the dashboard).
* **Bulk endpoint cost:** documented as ~100 budget units per call,
  but it replaces ~50k per-ticker calls for daily updates, so the
  per-update cost is two orders of magnitude better than per-ticker
  iteration.

For the SAMPLE_ROSTER (8 issuers) full backfill (eod + splits +
dividends, ~30y of history): expect ~24 calls (3 per ticker, each
returning the full history in one response). Universe pull is 2 calls
per exchange group regardless of size.

## Adjusted-close algorithm (step 4b)

CRSP-style backward adjustment. For bar at trading day ``t``:

```
adj_close[t] = close[t] * ∏ f_e
```

over corporate-action events ``e`` whose effective_date is **strictly
greater** than ``t`` (the ex-date itself does not receive the factor —
its raw close already trades at the post-event price).

Per-event factors:

* **stock_split** with EODHD ratio ``ratio_to / ratio_from`` (e.g. a
  4-for-1 has ``ratio_to=4``, ``ratio_from=1``):
  ``f = ratio_from / ratio_to``  (e.g. 0.25 for a 4-for-1).
* **cash_dividend** with amount ``D`` (the as-paid USD/share value
  from EODHD's ``unadjustedValue``) and pre-event close ``P`` (close of
  the trading day immediately before the dividend's ex-date):
  ``f = 1 - D / P``.

Events of other types (spinoffs, mergers, name changes) currently do
not affect adjusted close — those are stored in ``corporate_actions``
for provenance, but step 4b only consumes the two CA types listed.

The implementation in
[`adjustments.py`](../src/equity_research/data/ingestion/eodhd/adjustments.py)
walks bars in reverse chronological order with a single accumulator;
complexity is O(N + M) for N bars and M events.

Edge cases:

* Cash dividend whose ex-date precedes the issuer's first known bar:
  no pre-event close is available, so the event is skipped (the
  caller can audit by joining ``corporate_actions`` against the
  ``date`` column of the parquet output).
* Pre-event close of zero: factor pinned to 1.0 to avoid spurious
  blow-ups; that itself is a data-quality flag worth investigating.

## Parquet schema (step 4b)

Layout::

    {parquet_dir}/prices_daily/year={Y}/prices.parquet

One file per calendar year, holding bars for every security that
trades in that year. The schema (Polars):

| Column | Type | Source |
| ------ | ---- | ------ |
| security_id | Int64 | resolved from `security_tickers` |
| ticker | Utf8 | EODHD ``Code`` (e.g. AAPL, BRK-B) |
| date | Date | EODHD ``date`` (ISO YYYY-MM-DD) |
| open / high / low / close | Float64 | raw OHLC from `/eod` |
| volume | Int64 | raw volume from `/eod` |
| adjusted_close | Float64 | self-recomputed (see above) |

EODHD's vendor-side ``adjusted_close`` is **not** persisted; it is
fetched (so the on-disk JSON cache holds a complete copy of the API
response) but discarded after parsing. Cross-validation against our
recomputed value is a one-shot exercise during a backfill, not a
stored relationship.

## Universe scope (step 4a)

Per user directive 2026-05-09:

* `Type ∈ {Common Stock, Preferred Stock}`
* `Exchange ∈ {NYSE, NASDAQ, AMEX}`

ETFs, mutual funds, and PINK / OTC / BATS rows are dropped before any
DB write. Roughly: ~6–8k rows after filter for the US group (out of
~57k total, including delisted).

Survivorship handling: the loader pulls `?delisted=0` and
`?delisted=1` separately and merges the results. Delisted rows land in
`securities` with `delisting_date` set to the load date as a
placeholder; the precise delisting date is recovered later in step 4b
from each issuer's last `/eod` bar.

## Secret handling

Both vendors use `.env`-loaded keys read through
`equity_research.config.Settings`. No third-party API key is ever
passed through the assistant chat — see
`scripts/probe_eodhd.py` for the canonical pattern (also documented in
the persistent memory).
