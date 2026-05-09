# equity-research — assistant guide

Personal systematic equity factor research platform. Bitemporal data layer first, backtester later. Single-user research-grade infra; data integrity > feature breadth. See [README.md](README.md) for product framing and [docs/schema.md](docs/schema.md) for the data-model rationale.

## Working language

User communicates in Russian. **Reply in Russian** by default. **Code, identifiers, comments, docstrings, commit messages, and PR descriptions stay in English** — that's the established project convention (see existing files in `src/`).

## Build order

The project ships in numbered, reviewed steps. Don't pull scope from later steps into the current one.

| Step | Scope | Status |
| ---- | ----- | ------ |
| 1 | Bootstrap (tooling, package skeleton, logging/config) | done |
| 2 | PostgreSQL bitemporal schema + Alembic migrations | done |
| 3 | SEC EDGAR fundamentals ingestion | done |
| 4a | EODHD universe loader (active + delisted, NYSE/NASDAQ/AMEX common+preferred) | done |
| 4b | EODHD per-ticker prices + splits + dividends; vendor adjusted close in parquet at year=Y/prices.parquet | done |
| 4c | EODHD bulk-daily updater + ratio-drift sanity + EDGAR-internal sanity (CSV reports) | done |
| 5a | Universe construction (criteria + optional top-N + buffer band; PIT-correct via UniverseDataReader) | done |
| 5b | Rebalance scheduling (NYSE calendar; daily/weekly/monthly/quarterly; BacktestConfig with execution_lag_days) | done |
| 5c-i | Portfolio constructors (LongOnlyDecile, LongShortDecile; equal weight; gross/net exposure declared) | done |
| 5c-ii | Transaction costs (TransactionCostConfig + TransactionCostModel: spread, commission, borrow) | done |
| 5c-iii-A | Returns core (compute_holding_period: daily aggregate + weight drift + delisting handling) | done |
| 5c-iii-B | Risk-free rates (FlatRateProvider, FredRateProvider) + BacktestResults dataclass with metrics (Sharpe / Sortino / max drawdown / Calmar) | done |
| 5c-iii-C | Backtester engine (composes 5a/5b/5c-i/5c-ii/5c-iii-A/5c-iii-B); end-to-end integration test on synthetic data | done |
| 5d | Walk-forward validation (expanding + rolling; embargo; runner) | done |
| 5e | Reporting / tearsheet (Markdown + 3 PNG plots + CSV exports via matplotlib) | done |
| 5f+ | Purged k-fold validation (deferred per user choice) | pending |

When the user says "этап N" / "step N", map to this table. Each step lands as one or a few commits with tests + docs.

## Data layer invariants (sealed by smoke test test_rebrand_split_retroactive_adjustment)

The data layer guarantees the following invariants. Any change must preserve them, and the smoke test verifies them on each CI run.

1. **Active securities stay active across rebrands.** When a vendor ships a delisted ticker whose ISIN matches an active security, that security is NOT marked as delisted; instead a ticker_change CA is recorded.

2. **Persisted prices stay consistent with corporate actions.** When a CA's effective_date falls in any bulk window, the affected ticker's full price history is re-pulled to ensure persisted adjusted_close matches the current vendor adjustment basis.

3. **PIT ticker lookups work for any date in the data range.** valid_from on SecurityTicker reflects either first known filing date (EDGAR) or first bar date (EODHD prices), not ingestion date.

4. **Re-ingestion is idempotent.** Re-running any loader on previously-ingested data does not crash and does not corrupt history.

These invariants are non-negotiable. If a future change breaks any, the smoke test fails CI. Do not weaken these to make tests pass — fix the underlying issue.

## Tech stack and conventions

- Python 3.12, [uv](https://github.com/astral-sh/uv) for dependency management.
- PostgreSQL 16 via Docker Compose locally; Parquet (Polars + PyArrow) for time-series at rest.
- pydantic-settings for config (see [src/equity_research/config.py](src/equity_research/config.py)) — load env vars / `.env` through `Settings`, never read `.env` directly.
- structlog for JSON logs; ruff + mypy strict; pytest with `integration` marker for DB-backed tests.
- `src/` layout. Tests mirror `src/`. Migrations idempotent. Type hints everywhere, `mypy --strict` enforced.
- Dependencies are added per build step, not up-front.

## Day-to-day commands

```powershell
uv sync                                # install/refresh deps
uv run python -m alembic upgrade head  # apply migrations
uv run python -m pytest                # full suite (Postgres up)
uv run python -m pytest -m "not integration"  # unit-only
uv run ruff check; uv run ruff format
uv run python -m mypy src tests scripts
```

`uv run <cmd>` sometimes errors with `uv trampoline failed to canonicalize script path` on Windows. Workaround: invoke as `uv run python -m <module>` (e.g. `python -m mypy`, `python -m pytest`, `python -m alembic`).

## Repo quirks worth knowing

- DB fixtures live at [tests/data/conftest.py](tests/data/conftest.py) (lifted from `tests/data/storage/` in step 3 so ingestion tests can reuse them). Skip path uses `connect_timeout=3` so a missing Postgres returns fast.
- `tests/data/storage/conftest.py` is intentionally a near-empty stub now; don't put DB-engine fixtures there.
- Old project copy may still live at `e:\01_CODE\01_TRADING\QUANT_RESEARCH\equity-research\` from a pre-move state. If `pytest` ever collects duplicate tests from that path, it's a workspace-hygiene issue, not a step-3/4 bug.
- `.claude/settings.json` has unrelated user-level changes from earlier sessions; do not include it in step-related commits unless the user asks.

## Secret handling

Third-party API secrets (`EODHD_API_KEY`, `EDGAR_USER_AGENT`, etc.) live in `.env`. To explore an API the assistant doesn't know yet, write a probe script that reads the key through `Settings` and prints only the response shape — **never** ask the user to paste the secret in chat. Pattern: see [scripts/probe_eodhd.py](scripts/probe_eodhd.py).

## Persistent memory

The assistant's per-project memory lives at `C:\Users\Alex\.claude\projects\e--01-CODE-01-TRADING-equity-research\memory\` and is auto-loaded into every conversation. Update it when locking in new decisions, discovering vendor quirks, or learning user preferences. Don't duplicate content already in this `CLAUDE.md` or in `docs/`.

## Style reminders for the assistant

- Reviewable, bounded increments — no half-finished implementations.
- Default to no comments; only add when the *why* is non-obvious. Never reference current task / fix / commit in code comments.
- Match the scope of an action to what was actually requested. Confirm before destructive ops (force-push, `--no-verify`, `git reset --hard`, deleting branches/files outside `data/`).
- For step transitions, ask 3–4 design questions up front (vendor strategy, scope, storage, concurrency) before writing code — the user explicitly works that way.
