# Simplification plan

Concrete, ordered list of things to remove or simplify, by impact-to-effort ratio. Each item gives the change, what is gained, what risk you take on, and how to verify nothing broke.

> **Applicability check first.** Before acting on any item that names a function, file, or flag, grep for it and confirm it still exists in HEAD — this list is written against a snapshot.

The list is **ordered by ratio of (concept reduction × LOC removed) to (hours of work × risk)**. Top of the list is what you should do today; bottom is "do not do unless context changes".

---

## 1. Extract the duplicated `RateLimiter` (M1)

**Effort:** 15 min. **Risk:** ~zero. **LOC removed:** ~30. **Concepts removed:** 1 (the duplication).

**Change:** Move `RateLimiter` from both client modules into a shared `src/equity_research/data/ingestion/_http/rate_limiter.py`. Update both `client.py` modules to import it. Update tests if they construct it directly.

**Why this first:** The two implementations are byte-for-byte identical. The EODHD copy explicitly documents that extraction is trivial. Doing it now removes one of the project's "two-vendor" tax items at minimum cost. The next vendor (if any) becomes a one-line change.

**Verify:** `uv run python -m pytest tests/data/ingestion/edgar/test_client.py tests/data/ingestion/eodhd/test_client.py` — both client suites must still pass. `uv run python -m mypy src tests scripts` — no new errors.

---

## 2. Inline `_chunked` with `itertools.batched` (L5)

**Effort:** 5 min. **Risk:** zero. **LOC removed:** ~6. **Concepts removed:** 1 (custom helper).

**Change:** Replace `_chunked(rows, self.INSERT_CHUNK)` with `itertools.batched(rows, self.INSERT_CHUNK)`. Delete the helper.

**Verify:** `uv run python -m pytest tests/data/ingestion/edgar/`.

---

## 3. Pull `payload` into `_existing_ca_keys` to drop N+1 reads (M3)

**Effort:** 30 min. **Risk:** low. **LOC removed:** ~10. **Concepts removed:** 1 (helper round-trip).

**Change:** Change `_existing_ca_keys` to also fetch `payload`, return `dict[(action_type, effective_date), payload]`. Inline the comparison in `persist_corporate_actions`. Delete `_check_payload_match`.

**Why:** Removes a per-existing-CA `SELECT` round-trip on every re-run, simplifies the call site, and removes one helper.

**Verify:** `tests/data/ingestion/eodhd/test_ca_loader.py` already has `test_persist_warns_on_payload_mismatch` — must still pass.

---

## 4. Eager-load `Security.tickers` in `run_edgar_sanity_check` (M5)

**Effort:** 10 min. **Risk:** zero. **LOC removed:** 0; **performance gain** is what you're after.

**Change:** Add `.options(selectinload(Security.tickers))` to the SELECT in `run_edgar_sanity_check`.

**Verify:** `tests/data/ingestion/eodhd/test_sanity_edgar.py` must still pass; manually time a run on the SAMPLE_ROSTER and confirm it doesn't regress.

---

## 5. Either populate `successor_security_id` or drop it (H4)

**Effort:** 1–2 hours (drop path) or rolled into the C1 fix (populate path). **Risk:** low.

**Change (drop path):** Add a new Alembic migration that drops the column and the FK, update the model. Net: simpler schema, follows your "added per build step" rule.

**Change (populate path):** When fixing C1 (the FB→META universe loader bug), set `successor_security_id` on the *delisted* security pointing at the resolved active one.

**Why:** A column declared but never written or read is one of the highest cognitive-cost / lowest-value patterns in a young codebase. Either path resolves it.

**Verify:** `tests/data/storage/test_models.py` and the universe tests must pass. If dropping, run `alembic upgrade head; alembic downgrade -1; alembic upgrade head` to confirm round-trip.

---

## 6. Delete or move `data/access/__init__.py` until step 5 starts (H1)

**Effort:** 5 min. **Risk:** zero. **LOC removed:** 1.

**Change:** Delete the placeholder `__init__.py` (the empty docstring file). Update `README.md` not to advertise the layer until step 5 actually delivers it.

**Why:** A placeholder module that lies about being implemented is worse than no module — it lets readers (including future-you) assume PIT queries have a canonical home, when in reality every consumer is reimplementing them. Removing the placeholder is honest.

**When to undo:** Step 5 onset — re-create with the three functions sketched in `AUDIT_REPORT.md` H1.

**Verify:** No imports from `equity_research.data.access` exist (`grep -r "data.access" src tests scripts`). If clean, delete.

---

## 7. Pre-load year parquet once for `_check_drift` (M2)

**Effort:** 2 hours. **Risk:** low. **LOC removed:** 0; one helper added (~15 LOC), but performance becomes O(N) instead of O(N · file_size).

**Change:** In `ingest_bulk_day`, after `matched` is built, call a single helper that scans the latest year's parquet once and projects a `dict[security_id, (date, close, adjusted_close)]` of the previous bar per security. Pass that into `_check_drift` instead of `storage.read_security` per row.

**Why this only at #7:** Defer until the universe expands beyond SAMPLE_ROSTER. At 8 issuers it's not worth the complexity. Once you turn on the full ~6k-ticker universe in step 5, do this **before** the first daily bulk run.

**Verify:** `tests/data/ingestion/eodhd/test_bulk_loader.py` — all three tests must still pass.

---

## 8. Move (don't delete) the dormant CRSP engine (H3, option B)

**Effort:** 30 min. **Risk:** low. **LOC moved:** ~290 (engine + tests).

**Change:** Move `adjustments.py` to `src/equity_research/data/ingestion/eodhd/_phase2/adjustments.py` and the corresponding test directory. Update imports in `ca_loader.fetch_adjustment_events` (the only consumer outside tests). Document in `eodhd/__init__.py` that `_phase2/` is dormant audit code, not on the daily hot path.

**Why this low priority:** It is small, well-tested, correct (verified against the docstring's CRSP convention by the existing tests), and Phase 2 will need it. The simplification gain is purely *navigational* — readers of the active package directory shouldn't have to ask "is this on the hot path?". A subdirectory and a one-line note answers that visually.

**Risk:** Cluttering the import path is mild. If you'd rather just leave it as-is, the cost of carrying it is low. **This item is genuinely optional.**

**Verify:** All `tests/data/ingestion/eodhd/test_adjustments.py` tests must still pass.

---

## 9. Remove the silent `_iter_observations` accession truncation (L2)

**Effort:** 15 min. **Risk:** trivial.

**Change:** Either widen `accession_number` to `String(40)` and remove the truncate, **or** add a `_log.warning("edgar.parser.accn_truncated", ...)` when `len(str(accn_raw)) > _ACCN_MAX_LEN`.

**Why:** Removes the "silent data loss" hazard at near-zero cost. EDGAR's modern accession numbers are exactly 20 chars, so this rarely fires — but a future "join by accn" query will not be silently wrong.

**Verify:** `tests/data/ingestion/edgar/test_parser.py` — no test exercises a long accession; you can add one.

---

## 10. Rename `Statement.metadata` to `Statement.meta` (L1)

**Effort:** 30 min (one-time rename across enum, migration, and any test asserting the value). **Risk:** medium — string value changes flow into the seed migration.

**Change:** Rename the enum member and its persisted string. Add an Alembic migration that does `UPDATE metric_definitions SET statement = 'meta' WHERE statement = 'metadata';` and updates the seed.

**Why this is rated lower than its severity suggests:** The collision with SQLAlchemy's `MetaData` only bites if someone does `instance.metadata`. Today, no one does. The rename touches DB state, which is a non-trivial write for a cosmetic gain.

**When to do this:** Bundle with the next migration that touches `metric_definitions` for any reason. Do not do as a standalone change.

**Verify:** Full test suite + a migration round-trip.

---

## 11. **DO NOT** simplify the bitemporal model

The `(period_end, filing_date)` design, the surrogate `security_id`, the JSONB CA payload, and the EAV `fundamentals_facts` are all earning their complexity. The README + schema docs justify each clearly, the tests prove the invariants, and the alternatives (ticker as PK, typed wide CA tables, statement-per-table) would each be worse in concrete documented ways.

If anything tempts you to "simplify" these, reread `docs/schema.md` first.

---

## 12. **DO NOT** drop the EXCLUDE GIST constraints

They are cheap (one Postgres extension, two constraint declarations) and they catch the H2 ticker-rename bug at the DB layer, before bad data lands. They are part of why your data layer is going to keep working when the loaders evolve.

---

## What "after the simplification" looks like

If you do items 1–9 (skipping 10 and 11/12 as documented), you have:

- One canonical `RateLimiter` instead of two.
- One CA-payload comparison path instead of three (key check + payload reread + `_check_payload_match`).
- A `data/access/` directory that doesn't exist until it has content.
- A faster `_check_drift` that holds at production scale.
- A `successor_security_id` column with a clear policy (populated or absent).
- A non-silent EDGAR accession-number path.

Net LOC change: roughly `-80` to `-100` in `src/`, `-0` in `tests/`, depending on how you handle item 5 and 8.
The far more important wins are the three priority fixes in `PRIORITY_FIXES.md`, which add ~150 LOC for safety.

A simplification pass and a safety pass cancel out in line count and produce a smaller, more correct codebase. That is the right trade for a research data layer.
