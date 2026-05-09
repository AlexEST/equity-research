# equity-research

Personal systematic equity factor research platform for cross-sectional US equity strategies (Russell 1000–3000 universe, daily rebalance).

**Status:** early bootstrap. Data layer is being built first; backtester and strategy library follow.

> **Not** a fund product. Single-user research-grade infra. Priority: data integrity (point-in-time correctness, survivorship-bias-free, realistic costs) over feature breadth.

## Design principles

- **Data integrity > feature richness.** Better to support fewer factors correctly than many with hidden bugs.
- **Bitemporal storage.** Every fact has both an effective date (when it applies to) and a knowable date (when it was first available). Fundamentals use SEC filing dates, not period-end dates.
- **As-reported by default.** Restatements are kept but not used in backtests unless explicitly requested.
- **No look-ahead, no survivorship bias** at the data layer, enforced by point-in-time query APIs.

## Build order

The project is built in checkpointed steps; each step is reviewed before moving on.

| Step | Scope | Status |
| ---- | ----- | ------ |
| 1 | Project bootstrap (tooling, package skeleton, logging/config, CI-ready) | done |
| 2 | PostgreSQL schema + migrations (bitemporal fundamentals, securities, corporate actions, universe membership) | done |
| 3 | SEC EDGAR fundamentals ingestion (rate-limited, point-in-time) | done |
| 4 | EODHD daily prices + corporate actions + survivorship-free universe + sanity reports | done |
| 5a | Universe construction (criteria + optional top-N + Russell-style buffer band) | done |
| 5b | Rebalance scheduling (NYSE calendar; daily/weekly/monthly/quarterly) | done |
| 5c-i | Portfolio constructors (LongOnlyDecile, LongShortDecile) | done |
| 5c-ii | Transaction costs (spread + commission + borrow) | done |
| 5c-iii-A | Returns core (daily portfolio aggregation + weight drift) | done |
| 5c-iii-B | Risk-free rates (Flat + FRED 3M T-bill via fredapi) + BacktestResults metrics (Sharpe, Sortino, max DD, Calmar) | done |
| 5c-iii-C | Backtester engine (full pipeline composition) | done |
| 5d | Walk-forward validation (expanding + rolling; embargo; runner) | done |
| 5e | Reporting / tearsheet (Markdown + PNG plots + CSV exports) | done |
| 5f+ | Purged k-fold validation (deferred) | pending |

Vendor strategy and the rationale for self-recomputed adjusted close
live in [docs/data-sources.md](docs/data-sources.md).

## Tech stack

- Python 3.12, managed by [uv](https://github.com/astral-sh/uv)
- PostgreSQL 16 (via Docker Compose locally)
- Parquet (via PyArrow + Polars) for time-series at rest
- pydantic + pydantic-settings for config
- structlog for JSON logging
- ruff + mypy strict for lint / types
- pytest (with branch coverage on the data layer)

Libraries are added per build step, not up-front, to keep the dependency surface minimal.

## Local setup

Prerequisites: Python 3.12+ (uv will manage the actual interpreter), [uv](https://github.com/astral-sh/uv), Docker Desktop, Git.

> **Repo layout note:** the GitHub repo `AlexEST/equity-research` is the parent workspace; the Python project lives in the `equity-research/` subfolder. All commands below run inside that subfolder.

```powershell
# 1. clone (the GitHub repo is the parent; project lives one level down)
git clone https://github.com/AlexEST/equity-research.git quant-research
cd quant-research/equity-research

# 2. install deps (creates .venv with Python 3.12 pinned via uv)
uv sync

# 3. environment
Copy-Item .env.example .env
# edit .env for any local overrides

# 4. start Postgres
docker compose up -d

# 5. apply DB migrations
uv run alembic upgrade head

# 6. install pre-commit hooks
uv run pre-commit install

# 7. run the test suite (DB-backed tests are tagged `integration`)
uv run pytest                        # all tests (Postgres must be running)
uv run pytest -m "not integration"   # smoke only, no DB needed
```

### Day-to-day

```powershell
uv run alembic revision -m "add foo"   # new migration
uv run alembic upgrade head            # apply pending migrations
uv run alembic downgrade -1            # roll back one migration
uv run pytest                          # tests
uv run ruff check                      # lint
uv run ruff format                     # format
uv run mypy                            # types (strict)
```

### Ingest fundamentals from SEC EDGAR

```powershell
# .env: set EDGAR_USER_AGENT to a real "Org Name contact@example.com" string
# (SEC requires identifying contact info on every request).

# Default run: ingest the curated 8-issuer sample roster.
uv run python -m scripts.ingest_edgar

# Refresh a specific CIK, bypassing the on-disk JSON cache.
uv run python -m scripts.ingest_edgar --cik 320193 --refresh
```

Cached EDGAR JSON lands under `data/raw/edgar/{submissions,companyfacts}/`
(gitignored). Re-running the parser/loader on the cache costs zero SEC
requests; only `--refresh` re-hits the API. See
[docs/schema.md](docs/schema.md) for the bitemporal-query rationale and
[src/equity_research/data/ingestion/edgar/](src/equity_research/data/ingestion/edgar/)
for module-level docstrings on each ingestion stage.

## Repository layout

```
equity-research/
├── pyproject.toml          # dependencies, ruff, mypy, pytest config
├── docker-compose.yml      # local Postgres 16
├── alembic.ini             # migration config
├── alembic/
│   ├── env.py              # uses Settings.database_url unless overridden
│   └── versions/           # migration scripts
├── .pre-commit-config.yaml # ruff, mypy, hygiene hooks
├── .env.example            # template for local secrets
├── docs/
│   └── schema.md           # bitemporal data model rationale
├── scripts/
│   └── ingest_edgar.py     # SEC EDGAR ingestion CLI
├── src/equity_research/
│   ├── config.py           # pydantic-settings, .env, defaults
│   ├── logging.py          # structlog JSON
│   ├── data/
│   │   ├── ingestion/
│   │   │   └── edgar/      # SEC EDGAR fundamentals ingestion (step 3)
│   │   ├── storage/        # DB models, engine/session helpers
│   │   ├── validation/     # data quality checks
│   │   └── access/         # point-in-time query API
│   ├── universe/           # Russell 1000/2000/3000 construction
│   ├── backtester/
│   ├── strategies/
│   ├── validation/         # walk-forward, purged k-fold, Deflated Sharpe
│   └── reporting/
└── tests/                  # mirrors src/
```

## Conventions

- `src/` layout (no `equity_research/` at repo root) so test imports always go through the installed package.
- Type hints everywhere; `mypy --strict` is enforced.
- New modules ship with tests in the same commit; data-layer coverage target is >80%.
- Notebooks are exploratory only and not committed (`notebooks/scratch/` is gitignored). Anything reusable migrates to `src/`.
