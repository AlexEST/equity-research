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
| 1 | Project bootstrap (tooling, package skeleton, logging/config, CI-ready) | in progress |
| 2 | PostgreSQL schema + migrations (bitemporal fundamentals, securities, corporate actions, universe membership) | pending |
| 3 | SEC EDGAR fundamentals ingestion (rate-limited, point-in-time) | pending |
| 4 | Finazon daily price ingestion + corporate-action detection | pending |
| 5+ | Universe construction, vectorized cross-sectional backtester, walk-forward / purged k-fold validation, reporting | pending |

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

Prerequisites: Python 3.12+ (uv will manage the actual interpreter), [uv](https://github.com/astral-sh/uv), Docker, Git.

```powershell
# 1. clone
git clone https://github.com/AlexEST/equity-research.git
cd equity-research

# 2. install deps (creates .venv)
uv sync

# 3. environment
Copy-Item .env.example .env
# edit .env for any local overrides

# 4. start Postgres (used from Step 2 onward)
docker compose up -d

# 5. install pre-commit hooks
uv run pre-commit install

# 6. run the test suite
uv run pytest
```

## Repository layout

```
equity-research/
├── pyproject.toml          # dependencies, ruff, mypy, pytest config
├── docker-compose.yml      # local Postgres
├── .pre-commit-config.yaml # ruff, mypy, hygiene hooks
├── .env.example            # template for local secrets
├── docs/                   # data-source docs, design notes
├── scripts/                # CLI entry points (ingest, backtest, etc.)
├── src/equity_research/
│   ├── data/
│   │   ├── ingestion/      # ETL from Finazon, EDGAR
│   │   ├── storage/        # DB models, Parquet writers
│   │   ├── validation/     # data quality checks
│   │   └── access/         # point-in-time query API
│   ├── universe/           # Russell 1000/2000/3000 construction
│   ├── backtester/         # cross-sectional vectorized backtester
│   ├── strategies/         # factor strategy implementations
│   ├── validation/         # walk-forward, purged k-fold, Deflated Sharpe
│   └── reporting/          # performance reports
└── tests/                  # mirrors src/
```

## Conventions

- `src/` layout (no `equity_research/` at repo root) so test imports always go through the installed package.
- Type hints everywhere; `mypy --strict` is enforced.
- New modules ship with tests in the same commit; data-layer coverage target is >80%.
- Notebooks are exploratory only and not committed (`notebooks/scratch/` is gitignored). Anything reusable migrates to `src/`.
