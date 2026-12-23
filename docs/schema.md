# Schema design

This document explains the bitemporal data store and the rationale for choices that depart from the original spec. The implementation is in [src/equity_research/data/storage/models.py](../src/equity_research/data/storage/models.py); the initial migration is at [alembic/versions/20260508_1200_initial_schema.py](../alembic/versions/20260508_1200_initial_schema.py).

## Departures from the spec, with rationale

### 1. Surrogate `security_id` PK + separate `security_tickers` history table

**Spec:** `securities` keyed by ticker; `fundamentals_pit (ticker, ...)`; `universe_membership (universe_name, ticker, ...)`.

**Implemented:** `securities.security_id BIGINT PRIMARY KEY`. Tickers in `security_tickers (security_id, ticker, valid_from, valid_to)`.

**Why:** Tickers change. Common cases that broke ticker-as-key in production at fund-grade systems:

- FB → META rebrand (2022)
- FCAU → STLA on the Fiat-Chrysler / PSA merger
- GOOG vs GOOGL reclassification (Class A vs C share split)
- Any take-private / re-IPO (e.g. DELL, FLR)

Using ticker as the foreign key would force a multi-step join — and an as-of-date — every time we want to identify the right historical row. Surrogate PK collapses that to one indexed lookup.

### 2. Bitemporal fundamentals via `(period_end, filing_date)`, no explicit `restatement_id`

**Spec:** `fundamentals_pit (ticker, period_end, filing_date, metric, value, restatement_id)`.

**Implemented:** `fundamentals_facts (security_id, metric_id, period_end, filing_date, value, is_restatement, ...)`. No `restatement_id` chain column.

**Why:** With the bitemporal pair `(period_end, filing_date)`, the restatement chain is implicit. To answer "what was AAPL's 2023 Q3 revenue as known on 2024-02-15?":

```sql
SELECT value
FROM fundamentals_facts
WHERE security_id = :s AND metric_id = :m AND period_end = '2023-09-30'
  AND filing_date <= '2024-02-15'
ORDER BY filing_date DESC
LIMIT 1;
```

A separate `restatement_id` would duplicate that ordering and inevitably go stale. We keep `is_restatement BOOLEAN` for fast filtering ("give me all restatements") but it's derivable from the row's position in the chain.

### 3. Metric catalog (`metric_definitions`) + EAV facts table

**Spec:** flat `(ticker, period_end, metric, value)` row per fundamental fact.

**Implemented:** `metric_definitions (metric_id, name, source, source_concept, period_type, statement, unit, ...)` plus `fundamentals_facts.metric_id FK`.

**Why:** EDGAR's company-facts API ships data as `(us-gaap:Concept, period, value)` — i.e. EAV — so this maps 1:1 to the source. The catalog gives us per-metric typing that a flat table can't:

- `period_type` (instant vs duration) — needed to know whether `period_start` applies
- `unit` — USD vs shares vs ratio
- `source_concept` — for provenance and re-pulling
- `statement` — for grouped queries ("all balance-sheet items")

A wide table per statement (`income_statement_pit`, `balance_sheet_pit`, ...) was the alternative; rejected because EDGAR concepts don't cleanly partition (one company reports `Revenues`, another reports `RevenueFromContractWithCustomerExcludingAssessedTax`, schemas evolve every few years).

### 4. JSONB payload for `corporate_actions`

**Spec:** generic `corporate_actions` table.

**Implemented:** `corporate_actions (action_id, security_id, action_type, effective_date, knowable_date, payload JSONB, source, created_at)`.

**Why:** Action shapes diverge wildly:

- Split: `{ratio_from: 1, ratio_to: 4}`
- Cash dividend: `{amount: 0.24, currency: "USD", record_date, pay_date}`
- Spinoff: `{spinoff_security_id: ..., distribution_ratio: ...}`
- Merger: `{acquirer_security_id: ..., target_security_id: ..., terms: ...}`

A typed wide table would be 80% NULLs. One typed table per type would proliferate. JSONB lets us keep one row per action with shape validated in application code.

## Database-level integrity

We push as much correctness as we can into the schema:

- **EXCLUDE GIST constraints** on `security_tickers` and `universe_memberships` ensure non-overlapping `[valid_from, valid_to)` intervals per security/universe. This needs the `btree_gist` extension (created in the migration).
- **CHECK constraints** enforce within-row invariants:
  - `delisting_date` and `delisting_reason` go together or are both NULL
  - `delisting_date >= inception_date`
  - `valid_to > valid_from` on every history row
  - `knowable_date <= effective_date` on corporate actions (you can't know about it after the fact)
  - `filing_date >= period_end` on fundamentals (you can't file before the period closes)
  - `period_start < period_end` for duration metrics
- **UNIQUE constraint** on `(security_id, metric_id, period_end, filing_date)` makes the bitemporal key explicit.
- **Foreign keys** with `ON DELETE CASCADE` for owned children, `ON DELETE RESTRICT` on `metric_id` (deleting a metric definition with live facts is a bug, not a cascade).

## Indexing

The query patterns we built for:

| Pattern | Index |
| --- | --- |
| "what was security X's ticker on date Y" | `ix_security_tickers_security_id`, plus the EXCLUDE GIST |
| "what security_id has ticker T" (any time) | `ix_security_tickers_ticker` |
| "as-of fundamental: latest filing ≤ as_of_date" | `ix_fund_facts_pit_lookup (security_id, metric_id, period_end, filing_date DESC)` |
| "all corporate actions for security X by date" | `ix_corp_actions_security_effective` |
| "what was knowable in universe U on date D" | `ix_univ_mem_lookup (universe_id, valid_from, valid_to)` |

## What's intentionally **not** in this schema yet

- **`data_quality_flags`** — the validation layer will need a place to record flagged rows (extreme returns, zero-volume non-holiday days, etc.). Added in the step that introduces validation, not now, because the schema is dictated by the validator's needs and we haven't designed those yet.
- **Price tables** (`prices_daily`, `prices_intraday`) — these live as Parquet on disk per the architectural plan. A small `dataset_files` PG table to track parquet partitions may be added later if needed for invalidation/backfill tracking.
- **As-restated views** — restatements are stored, but a `fundamentals_as_reported(as_of_date)` query helper / view is part of the access layer, not the schema migration.

## Step 3: EDGAR ingestion

The bitemporal store is now populated from SEC EDGAR via
[src/equity_research/data/ingestion/edgar/](../src/equity_research/data/ingestion/edgar/).
Implementation choices worth recording (the code's own docstrings cover the
rest):

- **One endpoint, one cache.** Every CIK incurs exactly two HTTP calls — one
  to `/submissions/CIK*.json` (entity name + current tickers) and one to
  `/api/xbrl/companyfacts/CIK*.json` (every reported concept across
  history, including restatements). Both responses are written verbatim to
  `data/raw/edgar/` so reparsing the catalog or fixing a parser bug never
  re-hits SEC.
- **Curated metric catalog.** The seed migration `0002_seed_core_metrics`
  inserts us-gaap concepts (revenue, net income, total assets, EPS basic
  / diluted, opcf, capex, shares outstanding, etc.) and
  `0005_share_count_metrics` two more places a filing states its share count. Concepts outside the
  catalog are silently skipped at parse time; adding a metric is a single
  follow-up migration plus one entry in
  `equity_research.data.ingestion.edgar.metrics.CORE_METRICS`.
- **One rule for the share count.** About a quarter of issuers never tag
  `CommonStockSharesOutstanding`. Every filing is reduced to one count (cover
  page, else current balance sheet, else period average) in
  [share_counts.py](../src/equity_research/data/access/share_counts.py), and
  every share class under a CIK gets it. Numbers filed in the wrong unit (100x
  or more away from the issuer's last five years) and covers below half of the
  filing's other two counts are dropped. A split changes the count on its day
  rather than at the next filing; a spin-off that the vendor lists as a split
  does not. 20-F filers get no count, hence no market cap: they report ordinary
  shares while the US price is per ADS.
- **Restatement marking is derived.** The loader writes every
  `(period_end, filing_date)` row it sees; once a batch is in, a single
  `UPDATE` flips `is_restatement = TRUE` on all but the earliest filing per
  `(security_id, metric_id, period_end)`. The flag is therefore always
  consistent with the bitemporal chain — and queries that just want
  "as-reported on date X" don't need to care about it because the
  `MAX(filing_date) <= as_of` lookup on `ix_fund_facts_pit_lookup` already
  picks the right row.
- **Form filter.** Only 10-K, 10-Q, 20-F, 40-F and their `/A` amendments are
  ingested. 8-K facts are dropped: they republish numbers without
  consistent dating, and the small recall loss buys a clean bitemporal
  invariant.
- **Rate limiting.** A token-bucket limiter caps client calls below SEC's
  fair-access threshold (default 8 rps; SEC's ceiling is 10). Retries on
  429/5xx use exponential backoff; 404 fails fast (no such CIK).

The hand-curated `SAMPLE_ROSTER` (AAPL, MSFT, GOOGL, BRK-B, JPM, META,
STLA, DELL) exists to exercise edge cases the broader Russell-3000 will
hit later — ticker change (FB→META), merger-driven re-listing
(FCAU→STLA), take-private/re-IPO (DELL), financials-sector concept usage
(JPM), and dual-class shares (BRK, GOOGL/GOOG). It is **not** a universe;
universe construction is step 5+.
