# Priority fixes — before continuing the sprint

Five blockers. If you do not fix these before step 5+ research code starts running on the data layer, the sprint may produce results that look credible but are wrong.

Ordered by combined severity × likelihood of triggering in normal operation.

> **Verification policy.** Each fix below assumes the file paths and function names in the audit are still in HEAD. Before you change them, `grep` to confirm. If anything has moved or been renamed, the citations are stale, not load-bearing.

---

## 1. Fix the FB→META class of universe-loader rebrand bugs ⚠ Critical (C1)

**The bug:** [src/equity_research/data/ingestion/eodhd/universe.py:163-178](src/equity_research/data/ingestion/eodhd/universe.py#L163-L178) and `_resolve_security` (lines 197-222). When EODHD ships a `delisted=1` row whose ISIN matches an active security (e.g., FB carrying ISIN `US30303M1027`, same as META), the loader resolves to META, then runs the "is_delisted=True, not already_delisted" branch and sets `META.delisting_date = today`. **META is silently delisted.**

**Why it has to ship before step 5:** Every step-5 universe construction query (`SELECT security_id FROM securities WHERE delisting_date IS NULL OR delisting_date > :as_of`) excludes META. Factor scoring, returns, market-cap calculations: all of them lose META on the first universe re-run. You do not see this in the existing test suite because the test fixtures deliberately omit the collision.

**Fix sketch:**
1. In `_upsert_symbol`, change the `is_delisted=True, not already_delisted` branch to:
   - Look up the matched security's other open `SecurityTicker` rows (i.e., tickers ≠ `symbol.code` with `valid_to IS NULL`).
   - If at least one exists, treat this as a **rebrand**, not a delisting:
     - Close the matching `SecurityTicker` (current `_close_active_ticker` logic).
     - Optionally insert a `corporate_actions` row of type `ticker_change` with `payload = {old_ticker, new_ticker}` and `effective_date = today` (use `CorporateActionType.ticker_change` which already exists).
     - Optionally set `successor_security_id` on the delisted record (but that record is the *same* security here; there's no successor — the same security continues under a new ticker, which is exactly the case ticker_change is for).
     - **Do not** set `delisting_date`.
   - If **no** other open ticker exists, the security really has gone away → keep the existing logic (set `delisting_date`, etc).

2. In `_resolve_security`, document the precedence: ISIN match wins, but the caller must handle the "ISIN points to active security; current row is in the delisted slice" case explicitly. The function is correct; the caller is wrong today.

**Test:** Add `test_load_universe_rebrand_does_not_delist_active_security` driving:
- Active fixture has META with ISIN `US30303M1027`.
- Delisted fixture has FB with ISIN `US30303M1027`.
- After `load_universe`, assert `meta.delisting_date is None`, the FB ticker interval is closed, and the META ticker interval is open.

**Effort:** 2–3 hours including the test.

---

## 2. Replace the bulk drift check with a check that catches actual splits ⚠ Critical (C2)

**The bug:** [src/equity_research/data/ingestion/eodhd/bulk_loader.py:188-242](src/equity_research/data/ingestion/eodhd/bulk_loader.py#L188-L242). The current `_check_drift` compares `today.adj/today.close` to `yesterday.adj/yesterday.close`. After a real split, both ratios are 1.0 (vendor's adj on a non-future-event day = close), so no warning fires — but yesterday's persisted `adj_close` is now stale by a factor of `ratio_to/ratio_from`. The drift check misses the exact scenario its docstring claims to catch.

**Why it has to ship before step 5:** A momentum or low-vol factor that reads `adjusted_close` directly will compute a ~75% loss on every split-day, every time. This is the loudest example of a silent corruption bug.

**Fix sketch (low-effort, high-coverage):** Replace the per-row ratio check with a **price-jump** check:

```
implied_factor = persisted_close[t-1] / bulk_close[t]
```

For a normal trading day this is `≈ 1 ± a few %`. For a 4-for-1 split it's `≈ 4`. For a $40 special dividend on a $250 stock it's `≈ 1.19`. Threshold at, say, ±15% (configurable, default `DEFAULT_PRICE_JUMP_TOLERANCE = 0.15`).

When the threshold trips:
- If a `stock_split` CA exists in the gap, **still trigger a per-ticker re-pull** (vendor may have already re-adjusted history; we need our parquet to match). Log info, not warning.
- If a `cash_dividend` CA exists in the gap with magnitude `≈ jump × close`, **trigger a re-pull**. Log info.
- Otherwise, log a warning and write to `reports/drift_*.csv` (current behaviour).

**Implementation note:** Re-pull means calling `ingest_prices_for_ticker(... force_refresh=True)` for that ticker. That's already a function. Wire it as an optional callback or as a worklist file the user processes manually after the bulk run.

**Cheap-and-correct alternative:** Don't check for drift at all. **Always re-pull per-ticker `/eod` history** for any security with a CA whose `effective_date` falls inside the bulk window (typically just the bulk day). Cost: ~3 quota units per (CA, security) per day. For US, that's `~5 splits + ~50 dividends` × `3 calls` ≈ 165 calls/day, well within the 100k/day quota. This is simpler than drift-checking, doesn't have false negatives, and the existing per-ticker loader is reused.

**Test:** Add `test_bulk_retroactive_split_triggers_repull`:
- Seed AAPL with `close=500, adj=500` on day t-1.
- Seed a `stock_split` CA with `effective_date = t`, `ratio_to=4, ratio_from=1`.
- Bulk response for day t has `close=125, adj=125`.
- Assert that a re-pull was triggered (or — for the cheap alternative — that the per-ticker fetch was queued).

**Effort:** 1 day for the price-jump approach (with auto-repull) or ~2 hours for the "always re-pull on CA" approach. Recommend the latter for MVP.

---

## 3. Fix ticker → security_id PIT lookup at the source ⚠ Critical (C3)

**The bug:** [src/equity_research/data/ingestion/edgar/loader.py:163-195](src/equity_research/data/ingestion/edgar/loader.py#L163-L195) and [src/equity_research/data/ingestion/eodhd/universe.py:260-289](src/equity_research/data/ingestion/eodhd/universe.py#L260-L289). Both loaders open `SecurityTicker` rows with `valid_from = date.today()`. The schema is *built* for historical ticker history, but the data is *populated* as if every ticker just appeared today.

**Why it has to ship before step 5:** The first PIT query in step 5 will be ticker-by-name resolution. With today's data, every "what was AAPL on 2010-06-01" query returns nothing. You will not see this until you write the first factor — and then you will not know whether the factor is wrong or the data is.

**Fix sketch:** When opening a fresh ticker interval in either loader, set `valid_from`:
1. **Preferred path (EODHD prices loader, step 4b):** After fetching `/eod`, `valid_from = first_bar.date`. The prices loader at [prices_loader.py:229-264](src/equity_research/data/ingestion/eodhd/prices_loader.py#L229-L264) already does a similar refinement for the placeholder closed interval; extend it to also overwrite `valid_from` on the open interval.
2. **EDGAR loader:** Use `submission.first_filing_date` if you can extract it, else a sentinel like `1970-01-01` (with a comment explaining why).
3. **EODHD universe loader (4a):** Default to a sentinel (`1970-01-01`) and rely on step 4b's refinement for the SAMPLE_ROSTER and (later) the full universe.

The sentinel is intentionally far-past so PIT lookups don't silently miss; the refinement step gives the real date once price history is pulled.

**Test:** Extend `test_ingest_refines_delisting_date_and_ticker_window` to also assert that `placeholder.valid_from` matches the first bar's date (it already does; just promote that assertion to also cover the open-interval case for active securities).

**Effort:** Half day including tests. Could be split: ship the sentinel path now (10 min) and the refinement now (~2 hours).

---

## 4. EDGAR re-ingestion of a rebranded CIK currently crashes ⚠ High (H2)

**The bug:** [src/equity_research/data/ingestion/edgar/loader.py:163-195](src/equity_research/data/ingestion/edgar/loader.py#L163-L195). `_sync_current_tickers` is "additive only" — it never closes existing rows. The first time you re-ingest a CIK whose `submissions.tickers` list has changed (e.g. EDGAR reflects FB→META on the META CIK), the loader inserts a second open-ended `SecurityTicker` for the same security. The EXCLUDE GIST constraint on overlapping intervals rejects the insert. The transaction blows up.

**Why it has to ship before step 5:** Every re-run of `--mode prices --refresh` on the SAMPLE_ROSTER is a candidate to trip this. CIK 1326801 (Meta Platforms) is in the roster.

**Fix:** When `sub.current_tickers` has a code not in `existing_tickers`, also identify any `existing_tickers` row that is *not* in `sub.current_tickers` and has `valid_to IS NULL`. Close those rows (`valid_to = today`). Then insert the new ones. Wrap in a `session.begin_nested` so partial application doesn't strand half-closed history.

**Test:** Modify the fixtures to ship "TST" on first ingest and "TST_NEW" on second; assert two intervals exist with adjacent ranges and no GIST violation.

**Effort:** 1 hour.

---

## 5. Add a smoke test that drives the *known-bad* scenario before any factor runs ⚠ High

**Why this is in priority fixes, not just AUDIT_REPORT:** None of the four fixes above is provably correct without an integration test that drives the actual rebrand + split + retroactive-adjustment sequence end-to-end. Without that test, the next person (probably future-you in 6 months) will reintroduce one of these bugs.

**The smoke scenario:**
1. Active fixture: META (NASDAQ, ISIN `US30303M1027`).
2. Delisted fixture: FB (NASDAQ, same ISIN).
3. Per-ticker `/eod` for META covers 2020-01-01 through today, with a `4-for-1 split` on 2024-06-10. Bars before 2024-06-10 carry pre-split `close` (~500 range); bars on/after carry post-split (~125 range). Vendor `adjusted_close` is split-adjusted throughout.
4. Splits fixture has the 2024-06-10 split.
5. Drive: `load_universe(active+delisted)` → `ingest_prices_for_ticker(META)` → bulk simulation for a day after the split.
6. Assert:
   - `meta.delisting_date IS NULL`.
   - `security_tickers` has both an open META interval starting near 2020-01 and a closed FB interval ending around the rebrand date (or the test is a no-op for the FB closure if you don't model historical FB tickers yet).
   - `corporate_actions` has the 2024-06-10 split.
   - Parquet bars on `2024-06-09` have `close ≈ 500, adj ≈ 125` (ratio 0.25). Bars on `2024-06-10` have `close ≈ 125, adj ≈ 125` (ratio 1.0).
   - A bulk run on `2024-06-11` does **not** raise a drift warning (the split is recorded).
   - A simulated retroactive vendor re-adjustment **does** trigger the new check.

This is one integration test. ~150 LOC. It costs an hour to write and a permanent floor on the data-layer correctness invariants.

**Effort:** 1.5 hours including the fixtures.

---

## What you ship in step 5 vs. what you do not

After fixing items 1–5, your data layer holds the four invariants the project actually depends on:

1. Active securities stay active across rebrands.
2. Persisted prices stay consistent with the persisted CA history.
3. PIT ticker lookups work for any date inside the data range.
4. Re-ingestion of any CIK is idempotent and survives ticker history changes.

You do **not** need to fix the medium / low items (the simplification plan covers those at leisure). You also do **not** need to build the `data/access/` PIT API yet — H1 says it's deferable to step 5 onset.

**Estimated total effort for the priority fixes: 1–1.5 days of focused work.** That's ~10% of your remaining sprint and probably saves you a week of "why don't my factor results match published values?" investigation later.
