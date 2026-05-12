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

## Adjusted-close strategy

**Today (Phase 1, steps 4a–4c):** trust EODHD's `adjusted_close`. The
authoritative inputs to the adjustment factor are EODHD's own
`/splits` and `/div` endpoints, which are the inputs the vendor uses
to build the column we read. Self-recomputation introduces a chain
where bugs in our engine are indistinguishable from upstream changes;
trusting the vendor and policing drift is simpler and faster to ship.

**Re-pull on CA (step 4c):** every daily bulk update flags securities
whose corporate-action history has an entry between the previously
persisted bar's date and the bulk bar's date, and re-pulls per-ticker
`/eod` + `/splits` + `/div` (with `force_refresh=True`) for those
tickers. The vendor retroactively re-adjusts older bars after a CA;
re-pulling keeps our parquet aligned with the vendor's authoritative
adjustment series. A row per re-pull is recorded in
`reports/repull_<bulk_date>.csv` for operator audit. Cost is bounded
by the count of CAs across the universe per day (~tens to hundreds).
The earlier `adjusted_close / close` ratio drift check was replaced
because on a real split day vendor `adjusted_close` ≈ `close` on both
sides of the gap, so the ratio is invariant and the check would
silently miss the case it was meant to catch.

**Phase 2 (deferred):** the CRSP-style backward-adjustment engine is
implemented and tested in
[`adjustments.py`](../src/equity_research/data/ingestion/eodhd/adjustments.py)
but is not wired into the daily hot path. It exists as an audit tool:
when a discrepancy needs investigation we can re-derive
`adjusted_close` from raw OHLCV + our bitemporal CA history and diff
against the vendor column. Productionising it as the primary value
requires (a) an as-restated query model on `corporate_actions` and
(b) confidence that we beat EODHD on missed CAs — neither yet justified.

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

## Phase-2 adjustment engine (deferred)

The CRSP-style backward-adjustment math is built and tested but not
wired into the hot path. For bar at trading day ``t``:

```
adj_close[t] = close[t] * ∏ f_e
```

over corporate-action events ``e`` whose effective_date is **strictly
greater** than ``t``. Per-event factors:

* **stock_split** with ratio ``ratio_to / ratio_from``:
  ``f = ratio_from / ratio_to``.
* **cash_dividend** with amount ``D`` and pre-event close ``P``:
  ``f = 1 - D / P``.

The implementation in
[`adjustments.py`](../src/equity_research/data/ingestion/eodhd/adjustments.py)
walks bars in reverse chronological order with a single accumulator;
complexity O(N + M). It is exposed for audit / what-if queries today
and may become the primary value source in Phase 2 once the as-restated
CA query model lands.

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
| adjusted_close | Float64 | vendor-supplied from `/eod` (see strategy section above) |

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

## EDGAR backfill scope (step 6)

The EDGAR loader keys every issuer on CIK. To keep the per-CIK API
volume tractable (the SEC fair-access policy caps clients at 10 rps)
we backfill only the subset of CIK-resolved securities that *could*
realistically belong to the trading universe over the validation
window.

Scope rule (see `scripts/select_backfill_scope.py`):

* ``securities.cik`` already populated by the CIK resolver
  (`scripts/resolve_ciks.py`).
* Median **60-day mean dollar volume over the window 2020-2024** is
  at least $10M. "Median over the window" is robust to one-off
  liquidity spikes and recent IPOs whose tail is short.
* Not delisted before the window start. We want representative
  recent liquidity, not historical defunct large-caps.

The output is `data/edgar_backfill_scope.csv`
(`rank, security_id, cik, ticker, name, median_adv60_usd`). The CLI
also prints the top-50 and bottom-50 by liquidity for a visual
sanity check before the operator kicks off the actual backfill.

### EODHD price / volume convention (load-bearing for dollar volume)

EODHD's `/eod` payload uses an asymmetric adjustment convention that
catches engineers out:

| Field | Convention |
| --- | --- |
| `close` | Raw historical price as printed on the bar's date. |
| `volume` | Back-adjusted to **current-share equivalents** (post-split shares). |
| `adjusted_close` | Back-adjusted to "what one current share would be worth" on the bar's date (raw close × cumulative split / dividend factor). |

So the economically-correct dollar volume on each bar is
``adjusted_close * volume`` — both quantities live in the current-share
frame of reference. Using ``close * volume`` mixes raw price with
adjusted quantity and over-states dollar volume by the cumulative
split ratio:

* NVDA pre-2024-split: raw close $1224 × volume 528M shares
  (post-split equivalent) → ``close * volume = $647B`` (wrong) vs
  ``adjusted_close * volume = $64B`` (correct).
* The 2024-06-07 10:1 NVDA split is the most visible case; the
  same effect applies (more modestly) to every issuer with a split
  in our window.

### Vendor-sentinel filter

A small number of repeatedly reverse-split micro-caps (EJH, CISS,
etc.) ship with `adjusted_close = 999_999.9999` — a vendor placeholder
for "we can't compute a clean adjustment factor". Including those
bars in a median ADV calc produces nonsense ($1.27 trillion / day for
EJH); the selector drops bars where ``adjusted_close / close > 1000``
(no realistic cumulative split factor over a 14-year window exceeds
~50x, so any ratio above 1000 is unambiguously the sentinel).

## Secret handling

Both vendors use `.env`-loaded keys read through
`equity_research.config.Settings`. No third-party API key is ever
passed through the assistant chat — see
`scripts/probe_eodhd.py` for the canonical pattern (also documented in
the persistent memory).
