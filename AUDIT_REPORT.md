# Audit report — equity-research

External code review by an outside engineer, with the brief: this is a 4-week MVP for a single user, run by a beginner quant-engineer. Goal is reproducible point-in-time correctness on US equity factors, not production fund infrastructure.

Bottom line up front:

- **The engineering quality is high.** Naming, layout, schema design, EXCLUDE GIST constraints, atomic parquet writes, idempotent loaders, and the bitemporal `(period_end, filing_date)` model are all good calls. The code reads well. mypy strict + ruff strict + structured tests are healthy.
- **The complexity is *roughly* right for the stated goal.** Some over-engineering (a CRSP adjustment engine that's deliberately not on the hot path; payload-mismatch warnings; a custom drift check), but not catastrophic. ~3,000 LOC of source for a step-1-through-4 data layer is reasonable, not bloated.
- **There are three correctness bugs that will silently corrupt research results** if not fixed before the factor work in step 5+. They are listed in `PRIORITY_FIXES.md`. The most dangerous is the universe loader's behaviour around the FB→META rebrand class of events: today's loader will mark META delisted on the next universe run.
- **One architectural mismatch with the stated intent**: the schema is built for a bitemporal ticker history, but neither ingestion path actually populates it correctly for any date older than the first ingestion run. PIT ticker-by-name lookups for a date in 2015 will not work today. This is invisible right now but will block the backtester.

The rest of this document is organized by severity. Each finding cites file and line numbers and proposes a fix.

---

## Critical — silent correctness bugs that would corrupt research results

### C1. Universe loader can mark an active security as delisted on rebrand

**Files:** [src/equity_research/data/ingestion/eodhd/universe.py:163-178](src/equity_research/data/ingestion/eodhd/universe.py#L163-L178), [src/equity_research/data/ingestion/eodhd/universe.py:197-222](src/equity_research/data/ingestion/eodhd/universe.py#L197-L222)

**What:** When a row appears in the **delisted** slice from EODHD, `_resolve_security` matches by **ISIN first**. The FB→META rebrand is a name change, not a new security: META carries ISIN `US30303M1027`. EODHD's symbol list is observed in the test fixtures to ship a `delisted=1` row for `FB` carrying that same ISIN. The loader therefore:

1. Resolves the delisted `FB` row to META's existing `Security` (because ISIN matches).
2. Calls `_close_active_ticker(... ticker="FB" ...)` — finds no open `FB` ticker on META (only `META`), no-op.
3. Sets `security.delisting_date = today` and `delisting_reason = "other"` on META.

Net effect: **META is silently marked delisted** on the next universe load.

The same shape applies to FCAU→STLA and any future ticker change for an active issuer.

**Why it matters:** Step 5+ universe construction will exclude securities with `delisting_date IS NOT NULL` (or, equivalently, treat them as having last-traded that day). META disappears from the universe on every load. The price feed for META keeps writing bars to parquet via `_load_active_ticker_map` (which only filters on the open `SecurityTicker`, not the security's delisting flag), so the prices are there — but the security is excluded from research.

**Test coverage gap:** The test fixtures in [tests/data/ingestion/eodhd/fixtures.py:10-69](tests/data/ingestion/eodhd/fixtures.py#L10-L69) deliberately omit META from the active slice while including FB in delisted, so the existing universe tests do not exercise this collision. Production data does.

**Fix (~2 hours):**
- In `_upsert_symbol`, when `is_delisted=True`, **only** mark a security delisted if the matched security has no open `SecurityTicker` for any other ticker code (i.e., the matched security has nothing else trading). If it has another active ticker, treat the delisted row as "this old ticker is retired, the security continues" — close the old ticker interval (if it exists) but do not set `delisting_date`.
- Add a ticker-change record (`action_type="ticker_change"` already exists in the enum) to `corporate_actions` for the rebrand.
- Add a regression test driving `[active=META, delisted=FB]` simultaneously and asserting META's `delisting_date IS NULL`.

---

### C2. Bulk drift check misses the actual scenario it advertises

**Files:** [src/equity_research/data/ingestion/eodhd/bulk_loader.py:188-242](src/equity_research/data/ingestion/eodhd/bulk_loader.py#L188-L242), [docs/data-sources.md:65-71](docs/data-sources.md#L65-L71)

**What:** The drift check in `_check_drift` compares **today's bulk row's `adj_close/close` ratio** against the **previously persisted bar's `adj_close/close` ratio** in parquet. The doc and tests describe the intended catch as:

> A 4-for-1 split shows up in the bulk row but no CA is recorded yet — the drift check should flag it.

But that's not what the code computes. Walk through the realistic 4-for-1 split on AAPL:

- Yesterday's persisted bar: `close=500, adj=500` → ratio 1.0 (no future events at the time of write).
- Today's bulk bar (post-split): vendor returns `close=125, adj=125` → ratio 1.0 (no future events).
- Drift check: `|1.0 - 1.0| / 1.0 = 0.0` → no warning.

The vendor *retroactively re-adjusts yesterday's `adj`* to ~126 in their database, but our parquet still holds `adj=500` until we re-pull per-ticker. **The history is now silently inconsistent**: if the backtester computes returns on `adjusted_close`, it sees a ~75% loss on AAPL across the split day.

The test `test_bulk_drift_warning_without_ca` ([tests/data/ingestion/eodhd/test_bulk_loader.py:148-214](tests/data/ingestion/eodhd/test_bulk_loader.py#L148-L214)) acknowledges this in its own comments and contrives a different scenario (today's `adj=130, close=125`) just to make the drift check fire — but that scenario does not occur from a real split.

**Why it matters:** This is the highest-impact data-integrity check in the daily pipeline, and it does not catch the failure mode it claims to catch. Users will run the daily updater for months, see no warnings, and trust the parquet.

**Fix (~1 day):** Replace the per-row ratio drift check with a **price-jump** check that also re-pulls per-ticker history when triggered. Concretely:
- Compute `implied_split_factor = persisted_close[t-1] / bulk_close[t]`. For a normal trading day this is ≈ 1 ± a few %; for a 4-for-1 split it's ≈ 4. Threshold at, say, ±25%.
- If the jump exceeds the threshold and no `stock_split` CA exists for the gap, log a warning and either (a) auto-trigger a per-ticker re-pull, or (b) write the ticker to a re-pull worklist that the operator runs manually.
- If the jump matches a recorded split's `ratio_to/ratio_from`, re-pull anyway (vendor may have re-adjusted earlier history).

The current `recompute_adjusted_close` engine becomes useful here: after re-pull, run it and diff against the new vendor `adjusted_close` to confirm the per-ticker history is now consistent.

Alternative, lower-effort fix: **always re-pull per-ticker `/eod` history for any security with a CA whose `effective_date` lies within the bulk window**. Costs ~1 quota unit per CA-day per ticker, which is small.

---

### C3. Ticker → security_id resolution is not point-in-time correct

**Files:** [src/equity_research/data/ingestion/edgar/loader.py:163-195](src/equity_research/data/ingestion/edgar/loader.py#L163-L195), [src/equity_research/data/ingestion/eodhd/universe.py:260-289](src/equity_research/data/ingestion/eodhd/universe.py#L260-L289)

**What:** Both EDGAR and EODHD loaders open a new `SecurityTicker` row with `valid_from = date.today()` whenever they first see a ticker for an existing security. The `SecurityTicker` table is documented in [docs/schema.md:7-21](docs/schema.md#L7-L21) as the bitemporal ticker history that lets queries answer "what was security X's ticker on date Y" — but neither loader populates the historical mapping. AAPL's row will read `valid_from = 2026-05-09` even though the security has been called AAPL since 1980.

**Why it matters:** A backtester running as-of `2020-01-01` and looking up "what security_id does ticker `AAPL` resolve to" via:

```sql
SELECT security_id FROM security_tickers
 WHERE ticker = 'AAPL'
   AND valid_from <= DATE '2020-01-01'
   AND (valid_to IS NULL OR valid_to > DATE '2020-01-01')
```

returns **zero rows** because every `valid_from` is set to first-ingestion-date, well after 2020. PIT lookups by name are broken on the existing data. The schema is correct; the ingestion is wrong.

**Why it's not blocking right now:** Step 4b/4c never resolve tickers as-of date — they only need "is this ticker active right now?", and the open-ended `valid_to=NULL` rows satisfy that. Step 5+ is where this breaks.

**Fix (~half day):** When inserting a fresh `SecurityTicker`, default `valid_from` to a sentinel like `inception_date` (when known, e.g. from EDGAR submissions) or `EODHD's /eod first bar date` for that ticker. Pull this date from the per-ticker `/eod` first bar in step 4b — that's already running for SAMPLE_ROSTER. For securities where neither source is available, document the limitation and use a far-past sentinel (e.g. `1970-01-01`) so PIT lookups don't silently miss.

**Variant fix:** Add a one-shot script `scripts/backfill_ticker_history.py` that walks `securities` and rewrites `valid_from` from `min(/eod date)` once, after step 4b lands the price history. Less invasive.

---

## High — architectural drift from stated intent

### H1. The `data/access/` PIT query layer is empty

**Files:** [src/equity_research/data/access/__init__.py](src/equity_research/data/access/__init__.py)

**What:** The README and `docs/schema.md` advertise a `data/access/` PIT query API as the read-side abstraction. It exists as a one-line docstring. Every PIT lookup currently happens inline in tests or in the EDGAR sanity report.

**Why it matters:** Step 5+ (universe construction, factor scoring, backtester) will need a single canonical place that implements the bitemporal query patterns from `docs/schema.md` (lines 89-96). Without it, each consumer will reimplement the lookup, drift will happen between them, and PIT bugs become per-consumer rather than systemic.

**Fix (~1 day; deferrable to step 5):** Add three functions:
- `as_reported(session, security_id, metric_name, as_of_date) -> Decimal | None` (latest filing ≤ as_of_date)
- `ticker_as_of(session, security_id, as_of_date) -> str | None`
- `members_as_of(session, universe_name, as_of_date) -> set[int]`

This is well-defined, testable in isolation, and removes the next class of PIT bugs at the source. Could be deferred to step 5 since nothing currently consumes it — but **a placeholder module that lies about being implemented is worse than no module**; consider deleting `__init__.py` until step 5 actually starts on it.

---

### H2. EDGAR `_sync_current_tickers` cannot survive a ticker rename

**Files:** [src/equity_research/data/ingestion/edgar/loader.py:163-195](src/equity_research/data/ingestion/edgar/loader.py#L163-L195)

**What:** The loader is "additive only" — it never closes existing `SecurityTicker` rows. If EDGAR's submissions payload ever ships a different current ticker for the same CIK (e.g. FB→META), the loader will try to insert a new `(security_id, ticker="META", valid_from=today, valid_to=NULL)` row. The existing `(security_id, ticker="FB", valid_from=..., valid_to=NULL)` row also has `valid_to=NULL`, so the EXCLUDE GIST `exc_security_tickers_no_overlap` will reject the insert. The whole batch transaction fails.

**Why it matters:** First time you re-ingest a CIK that has rebranded, the loader crashes. There is no recovery path in the code.

**Fix (~1 hour):** When a tickers list comes back with a code not in the existing set, **also** check whether the existing set has open intervals for tickers not in the incoming list. If yes, close them: `valid_to = today` on the stale ones, then insert the new one. Wrap in a transaction. Add a test that rebrands an existing CIK between two `ingest_cik` runs and asserts both intervals exist with adjacent ranges.

---

### H3. The CRSP `recompute_adjusted_close` engine is dead code on the current path

**Files:** [src/equity_research/data/ingestion/eodhd/adjustments.py](src/equity_research/data/ingestion/eodhd/adjustments.py), [tests/data/ingestion/eodhd/test_adjustments.py](tests/data/ingestion/eodhd/test_adjustments.py)

**What:** `adjustments.py` (~125 LOC) plus its tests (~165 LOC) implement a CRSP-style backward-adjustment engine. The persisted `adjusted_close` in parquet is the **vendor-supplied** value (per the explicit 2026-05-09 directive). The engine is only reachable as an audit tool, and nothing in the codebase calls it today. Memory file `project_step4_eodhd_state.md` calls this out explicitly:

> CRSP-style adjustment engine became dormant audit code.

**Why it matters in this audit:** It is correctly built (the math walks bars in reverse with a single accumulator and is tested against split-then-dividend compounding), but it is currently 290 LOC of code-and-tests that have to be maintained, kept compatible with `corporate_actions` schema changes, and re-read whenever someone reviews this directory — for zero current consumer. It will be valuable in Phase 2; right now it is overhead.

**Fix (no action vs. ~30 min):**
- **Option A (recommended for MVP):** Leave it in place. It is small, well-tested, and the cost of removal + later restoration likely exceeds the cost of carrying it.
- **Option B:** Move it to `src/equity_research/data/ingestion/eodhd/_phase2/adjustments.py` so the directory listing for active code shrinks. Document that it's dormant in the package `__init__.py`.
- **Option C (don't):** Delete it. The math is non-trivial to re-derive correctly under split-then-dividend compounding, and the tests are the proof of correctness. Don't delete.

This is not a problem of correctness; it's a maintainability tax. Treat it as low-priority.

---

### H4. `successor_security_id` declared but never written or read

**Files:** [src/equity_research/data/storage/models.py:123-127](src/equity_research/data/storage/models.py#L123-L127), [alembic/versions/20260508_1200_initial_schema.py:46-50](alembic/versions/20260508_1200_initial_schema.py#L46-L50)

**What:** The schema has `successor_security_id` for tracking M&A successor links. Nothing populates it; nothing reads it. The mass FB→META class of events (handled correctly elsewhere) would naturally populate this column, but no loader does.

**Why it matters:** Either it's load-bearing for future work (in which case it should be populated by step 4a's delisted-slice handling, which already detects rebrands), or it's not (in which case it shouldn't be in the schema yet).

**Fix (~30 min, optional):** When fixing C1, write the successor link as part of the rebrand handling. Otherwise drop the column from the migration to honour "added per build step, not up-front" (your own README convention).

---

## Medium — maintainability issues

### M1. `RateLimiter` is duplicated between EDGAR and EODHD clients

**Files:** [src/equity_research/data/ingestion/edgar/client.py:72-106](src/equity_research/data/ingestion/edgar/client.py#L72-L106), [src/equity_research/data/ingestion/eodhd/client.py:69-99](src/equity_research/data/ingestion/eodhd/client.py#L69-L99)

The two implementations are byte-for-byte identical. The EODHD copy explicitly comments "Local copy of the EDGAR-side limiter ... extracting later is trivial". Two vendors is the threshold; do the trivial extraction now.

**Fix (~15 min):** Move to `src/equity_research/data/ingestion/_http/rate_limiter.py`, import from both clients. Net: ~30 LOC removed.

### M2. `_check_drift` reads the entire year parquet per-security, on every bar

**Files:** [src/equity_research/data/ingestion/eodhd/bulk_loader.py:200-211](src/equity_research/data/ingestion/eodhd/bulk_loader.py#L200-L211)

For each bar in the bulk response (one per active security), `storage.read_security(...)` walks all year directories and `pl.read_parquet`s each file. With SAMPLE_ROSTER (8 issuers) this is irrelevant. Scaled to a realistic 6-8k US equities, that's ~8k full-year parquet reads, ~8 × the file size in IO per bulk run.

**Fix (~2 hours):** In `ingest_bulk_day`, pre-load the previous year's file once with `pl.scan_parquet` and project to `(security_id, max(date), close, adjusted_close)` per security. Pass that mapping into `_check_drift`. Net: O(N) instead of O(N · file_size). Defer if the universe stays at SAMPLE_ROSTER.

### M3. `_check_payload_match` does a per-CA payload re-read

**Files:** [src/equity_research/data/ingestion/eodhd/ca_loader.py:193-225](src/equity_research/data/ingestion/eodhd/ca_loader.py#L193-L225)

For every existing CA the loader skips, it issues a follow-up `SELECT payload FROM corporate_actions WHERE ...` to compare against the incoming payload. With a CIK that has 30 years of dividends (~120 quarterly + special dividends), that's 120 extra round-trips per re-run.

**Fix (~30 min):** Pull `payload` along with the existing-keys query in `_existing_ca_keys` (one extra column, same query). Compare in memory.

### M4. Bulk drift report path uses `date.today()` rather than the bulk session's date

**File:** [src/equity_research/data/ingestion/eodhd/bulk_loader.py:271-287](src/equity_research/data/ingestion/eodhd/bulk_loader.py#L271-L287)

```python
today = date.today().isoformat()
report_path = dir_path / f"drift_{today}.csv"
```

If the user pins `--bulk-date 2026-05-08` to backfill yesterday's bulk, the report still names itself `drift_<today>.csv`. Two backfills on the same wall-clock day overwrite the same report file.

**Fix (~5 min):** Pass `bulk_date` (or `bar_date` from the warning) into `_write_drift_report` and use it in the filename.

### M5. `_resolve_display_ticker` uses lazy-loaded relations under a tight loop

**File:** [src/equity_research/data/ingestion/eodhd/sanity_edgar.py:142-157](src/equity_research/data/ingestion/eodhd/sanity_edgar.py#L142-L157)

`security.tickers` is a lazy SQLAlchemy relationship (`lazy="select"`). Iterating over `by_security` and calling `_resolve_display_ticker(security)` issues one extra SELECT per security. For 100s-of-securities sanity reports this is fine; for 10k+ it's slow. Eager-load with `selectinload(Security.tickers)` in the original `sa.select(...)`.

**Fix (~10 min):** Add `.options(selectinload(Security.tickers))` to the query at line 62-67.

### M6. Universe loader uses `date.today()` (UTC by default) and never validates exchange-close timing

**Files:** [src/equity_research/data/ingestion/eodhd/universe.py:102](src/equity_research/data/ingestion/eodhd/universe.py#L102)

The user runs from EE timezone (UTC+2/+3). `date.today()` in Python returns the local date. NYSE closes at 16:00 ET = 22:00–23:00 EE. A run started at 23:55 EE on Friday could see a Saturday date locally if the clock has ticked over. Combined with EODHD's `/eod-bulk-last-day` returning "latest" (which on Saturday morning EE is still Friday's bar), there is a small but real off-by-one risk: today=Saturday, bulk row=Friday, drift report tagged Saturday.

**Why it matters:** Mostly cosmetic for now. Becomes operationally annoying when filing reports.

**Fix (~30 min):** Make the "as of" date explicit in the CLI (`--as-of`) and pass it through. Document that the loader's notion of "now" is the trading day, not the wall clock. Add a tiny helper `trading_day_for(now: datetime) -> date` that consults market hours.

### M7. Float precision: prices stored as `Float64` even though source is `Decimal`

**Files:** [src/equity_research/data/ingestion/eodhd/storage.py:30-42](src/equity_research/data/ingestion/eodhd/storage.py#L30-L42), [src/equity_research/data/ingestion/eodhd/prices_loader.py:200-205](src/equity_research/data/ingestion/eodhd/prices_loader.py#L200-L205)

The EODHD schema models OHLC and `adjusted_close` as `Decimal` for parser-side rigour, but the parquet schema is `Float64`. There is a `float()` cast in `_build_frame`. For factor research at daily frequency this is fine — the relative error of float64 on prices in [0.01, 1e6] is well below any sensible tolerance. **Not a real bug**, but worth documenting in `data-sources.md` so a future reader doesn't conclude the project is silently dropping precision.

**Fix (no code change; ~5 min docs):** Add a one-liner to the schema description in `data-sources.md` noting the deliberate downcast.

---

## Low — nice-to-haves and style

### L1. `CorporateActionType.metadata` value would collide if used as an SQLAlchemy ORM attribute

**File:** [src/equity_research/data/storage/models.py:85-92](src/equity_research/data/storage/models.py#L85-L92)

`Statement.metadata = "metadata"`. If anyone ever queries `MetricDefinition.statement` in a loop and inspects via `metric.metadata` they'll hit `MetricDefinition.metadata` (the SQLAlchemy table catalog) instead of the value. Rename to `meta` or `info`.

### L2. Accession-number truncation is silent

**File:** [src/equity_research/data/ingestion/edgar/parser.py:215](src/equity_research/data/ingestion/edgar/parser.py#L215)

`accession = str(accn_raw)[:_ACCN_MAX_LEN]` — silently truncates to 20 chars. EDGAR accession numbers are always 20 chars (`0000320193-23-000106`), but the comment says "older filings can be longer". If that ever fires, a downstream "join by accession_number" will silently miss.

**Fix:** Either widen the column to 40 chars and remove the truncate, or log a warning when truncation actually happens.

### L3. `Decimal(str(obs["val"]))` is the canonical pattern but worth a one-line comment

**File:** [src/equity_research/data/ingestion/edgar/parser.py:204](src/equity_research/data/ingestion/edgar/parser.py#L204)

A reader unfamiliar with the JSON-float-to-Decimal idiom may not recognize this. One-line comment.

### L4. `Settings.parquet_dir` is `Path("data/parquet")`, relative to CWD

**File:** [src/equity_research/config.py:70](src/equity_research/config.py#L70)

Running the CLI from a different directory writes parquet to a different tree silently. Either resolve to absolute (`Path("data/parquet").resolve()`) or document the CWD requirement.

### L5. `_chunked` reimplements `itertools.batched`

**File:** [src/equity_research/data/ingestion/edgar/loader.py:275-279](src/equity_research/data/ingestion/edgar/loader.py#L275-L279)

Python 3.12+ has `itertools.batched(seq, size)`. Drop the helper.

### L6. Test fixture `tests/data/ingestion/eodhd/fixtures.py:11` understates the realistic universe

The fixture has 6 active rows for the entire US universe. It's clearly synthetic, but the docstring should make that explicit so a reader doesn't think this is representative.

### L7. `_print_bulk_summary` formatting uses `{w.drift:.4%}`

**File:** [scripts/ingest_eodhd.py:335](scripts/ingest_eodhd.py#L335)

Cosmetic: 4 decimal places of percentage on a 0.1% threshold means warnings print as `0.1500%`. Fine.

### L8. `pyproject.toml` ignores `PLR0913` globally

**File:** [pyproject.toml:62](pyproject.toml#L62)

Reasonable for finance APIs, but you can scope it to specific modules with `per-file-ignores` rather than a blanket project-wide ignore.

---

## Concept-by-concept: complexity is roughly right

Reviewing against your "is the code drifting from minimal scope" concern:

| Concept | Verdict |
| --- | --- |
| Bitemporal `(period_end, filing_date)` model | **Earned.** This is the *whole point* of the project; complexity here is the product. |
| `EXCLUDE GIST` non-overlap constraints | **Earned.** Pushes invariants into the DB so application bugs can't violate them. |
| JSONB payload on `corporate_actions` | **Earned.** Action shapes diverge enough that typed columns would be 80% NULL. |
| Metric catalog + EAV facts | **Earned.** Maps 1:1 to EDGAR's companyfacts shape; avoids per-statement table proliferation. |
| Year-partitioned parquet | **Earned at small scale, will need rework at 6-8k tickers.** Acceptable for MVP. |
| Per-vendor RateLimiter | **Slight over-engineering** (duplicated, see M1). |
| CRSP `recompute_adjusted_close` engine + tests | **Currently dead code (290 LOC).** Per-user directive 2026-05-09. Keep but flag. |
| Drift sanity check | **Wrong tool for the job (C2).** Replace, don't extend. |
| EDGAR sanity self-consistency report | **Earned.** Catches join bugs cheaply. Limited PIT value. |
| `_check_payload_match` mismatch warnings | **Marginal.** Useful in theory, expensive in DB round-trips (M3). |
| `data/access/` PIT API | **Missing.** See H1. |
| Multi-CIK `--commit-per-cik` in CLI | **Earned.** Two batch modes is the minimum useful set. |

**Net LOC estimate:**
- Removable now without loss of functionality: ~80 LOC (M1 dedup, M3 query consolidation, L5 chunked, possibly L1-L2 cleanups).
- Removable with one decision: ~290 LOC (CRSP engine + tests, if you decide it's not worth carrying).
- Should be added for safety: ~150 LOC (C1 fix + test, C2 fix + test, C3 backfill + test, H1 access layer skeleton).

So a net flat-to-slightly-negative LOC delta after the priority fixes. That's the right shape for a 4-week MVP.

---

## Test invariant coverage

The tests you have are good integration / parser / schema tests. The tests you **don't** have are the ones that catch the bugs in this audit:

- ❌ FB→META rebrand on universe re-run (would catch C1, H2).
- ❌ Split-induced retroactive vendor adjustment (would catch C2).
- ❌ As-of ticker resolution on a date older than ingestion (would catch C3).
- ❌ End-to-end "as-of-date momentum 12-1 on N issuers using PIT data" (would catch a whole class of look-ahead bugs).
- ❌ Cross-validation against Kenneth French data library — explicitly listed as TODO in the audit brief; not yet started, which is appropriate for the current step.
- ✅ Bitemporal restatement chain (`test_pit_query_recovers_as_reported_value`).
- ✅ EXCLUDE GIST rejection.
- ✅ Adjustment math under split-then-dividend compounding.
- ✅ Loader idempotency (both EDGAR and EODHD).

The single highest-leverage test to add is **the FB→META rebrand test**, because it pins down the C1 fix.
