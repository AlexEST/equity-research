"""End-to-end validation of the Momentum 12-1 long-only strategy.

Per user spec 2026-05-09. STOPS after the report; no Phase-2 work.

Pipeline:

1. Build the engine: UniverseBuilder (mcap filter disabled because
   EDGAR fundamentals are not loaded — see report for rationale)
   plus Momentum_12_1 signal plus LongOnlyDecile plus default
   TransactionCostConfig.
2. Run the main backtest 2010-01 -> 2024-12, monthly rebalance,
   100k initial capital.
3. Run cost sensitivity at 5 / 10 / 20 / 30 bps round-trip.
4. Pull SPY from parquet (assumes prior `--mode prices --ticker SPY`
   ingest) and the French UMD monthly factor (cached on disk).
5. Write plots + Markdown report at
   ``results/momentum_validation/momentum_validation.md``.

Backfill prerequisites (run before this script):

    uv run python -m scripts.ingest_eodhd --mode universe
    # Insert SPY benchmark security manually into Postgres, then:
    uv run python -m scripts.ingest_eodhd --mode prices --ticker SPY \
        --primary-exchange "NYSE ARCA"
    uv run python -m scripts.ingest_eodhd --mode prices  # SAMPLE_ROSTER
    # OR full-universe prices ingestion (heavy; document quota use)
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import sqlalchemy as sa

from equity_research.backtester.costs import (
    TransactionCostConfig,
    TransactionCostModel,
)
from equity_research.backtester.engine import (
    BacktestEngine,
    EngineDependencies,
)
from equity_research.backtester.rates import FlatRateProvider
from equity_research.backtester.results import BacktestResults
from equity_research.backtester.scheduling import BacktestConfig
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.models import Security, SecurityTicker
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger
from equity_research.portfolio.decile import LongOnlyDecile
from equity_research.signals.momentum import Momentum12_1Prefetched
from equity_research.universe.data_access import UniverseDataReader
from equity_research.universe.rules import (
    UniverseBuilder,
    UniverseConfig,
)

_log = get_logger(__name__)

_DEFAULT_OUTPUT_DIR = Path("results/momentum_validation")
_RF_FALLBACK_ANNUAL = 0.025  # 2.5% if FRED is not configured
_MIN_OBS_FOR_STD = 2


@dataclass
class CostSensitivityResult:
    bps: float
    total_return: float
    annualized_return: float
    sharpe: float
    max_drawdown: float
    total_costs: float


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)

    universe_config = UniverseConfig(
        min_price=5.0,
        min_market_cap=0.0,  # disabled — EDGAR fundamentals not loaded
        min_adv_60d=5_000_000.0,
        min_listing_days=252,
    )

    _log.info("validate.start", start=str(args.start), end=str(args.end))

    with session_scope() as session:
        builder = UniverseBuilder(
            config=universe_config,
            data=UniverseDataReader(session, storage),
        )
        signal = Momentum12_1Prefetched(storage=storage)
        deps = EngineDependencies(
            universe_builder=builder,
            portfolio=LongOnlyDecile(),
            cost_model=TransactionCostModel(),
            rate_provider=FlatRateProvider(annual_rate=_RF_FALLBACK_ANNUAL),
            prices_storage=storage,
            signal_fn=signal,
        )

        # Main backtest --------------------------------------------------
        engine = BacktestEngine(
            config=BacktestConfig(rebalance_frequency="monthly"),
            deps=deps,
        )
        main_results = engine.run(
            start=args.start, end=args.end, initial_capital=args.initial_capital
        )

        # Cost sensitivity ----------------------------------------------
        sensitivity = _run_cost_sensitivity(
            base_deps=deps,
            start=args.start,
            end=args.end,
            initial_capital=args.initial_capital,
            bps_levels=(5.0, 10.0, 20.0, 30.0),
        )

        # Universe size over time --------------------------------------
        universe_sizes = _universe_sizes(builder, main_results)

        # SPY benchmark -------------------------------------------------
        spy_returns = _spy_daily_returns(session, storage, args.start, args.end)

    # French UMD --------------------------------------------------------
    french_dir = _french_cache_dir(settings)
    try:
        umd_monthly = FrenchDataFetcher(cache_dir=french_dir).fetch_umd_monthly()
        umd_corr = _strategy_umd_correlation(main_results.daily_total_returns, umd_monthly)
    except Exception as exc:  # vendor / network / parser failure
        _log.warning("validate.french.fetch_failed", error=str(exc))
        umd_monthly = pd.Series(dtype="float64", name="umd")
        umd_corr = float("nan")

    # Plots + report ----------------------------------------------------
    _write_plots(main_results, spy_returns, universe_sizes, output_dir)
    report_path = output_dir / "momentum_validation.md"
    report_path.write_text(
        _render_report(
            main_results=main_results,
            sensitivity=sensitivity,
            spy_returns=spy_returns,
            umd_monthly=umd_monthly,
            umd_corr=umd_corr,
            args=args,
            universe_config=universe_config,
        ),
        encoding="utf-8",
    )

    _log.info("validate.done", report=str(report_path))
    print(f"Validation report written to {report_path}")
    return 0


# ----- backtest variants -------------------------------------------------


def _run_cost_sensitivity(
    *,
    base_deps: EngineDependencies,
    start: date,
    end: date,
    initial_capital: float,
    bps_levels: tuple[float, ...],
) -> list[CostSensitivityResult]:
    out: list[CostSensitivityResult] = []
    for bps in bps_levels:
        cfg = TransactionCostConfig(cost_bps_round_trip=bps)
        deps = EngineDependencies(
            universe_builder=base_deps.universe_builder,
            portfolio=base_deps.portfolio,
            cost_model=TransactionCostModel(cfg),
            rate_provider=base_deps.rate_provider,
            prices_storage=base_deps.prices_storage,
            signal_fn=base_deps.signal_fn,
        )
        engine = BacktestEngine(
            config=BacktestConfig(rebalance_frequency="monthly"),
            deps=deps,
        )
        r = engine.run(start=start, end=end, initial_capital=initial_capital)
        out.append(
            CostSensitivityResult(
                bps=bps,
                total_return=r.total_return,
                annualized_return=r.annualized_return,
                sharpe=r.sharpe_ratio,
                max_drawdown=r.max_drawdown,
                total_costs=r.total_costs,
            )
        )
    return out


def _universe_sizes(builder: UniverseBuilder, results: BacktestResults) -> pd.Series:
    """Re-call the builder on each rebalance date, collect the size."""
    if results.turnover_per_rebalance.empty:
        return pd.Series(dtype="int64", name="universe_size")
    sizes: dict[pd.Timestamp, int] = {}
    prev: set[int] | None = None
    for ts in results.turnover_per_rebalance.index:
        d = ts.date() if hasattr(ts, "date") else ts
        members = builder.get_universe(d, previous_universe=prev)
        sizes[ts] = len(members)
        prev = members
    return pd.Series(sizes, name="universe_size", dtype="int64")


# ----- SPY benchmark -----------------------------------------------------


def _spy_daily_returns(
    session: sa.orm.Session,
    storage: PricesStorage,
    start: date,
    end: date,
) -> pd.Series:
    """Resolve SPY in the DB (any exchange), read its parquet bars,
    return daily total returns (pct_change of adjusted_close)."""
    spy = session.scalars(
        sa.select(Security)
        .join(SecurityTicker, Security.security_id == SecurityTicker.security_id)
        .where(SecurityTicker.ticker == "SPY")
        .limit(1)
    ).first()
    if spy is None:
        _log.warning("validate.spy.not_in_db")
        return pd.Series(dtype="float64", name="spy_return")

    history = storage.read_security(spy.security_id)
    if history.is_empty():
        _log.warning("validate.spy.parquet_empty", security_id=spy.security_id)
        return pd.Series(dtype="float64", name="spy_return")

    df = pd.DataFrame(
        {
            "date": history["date"].to_list(),
            "adjusted_close": history["adjusted_close"].to_list(),
        }
    )
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")
    df = df.loc[pd.Timestamp(start) : pd.Timestamp(end)]
    return df["adjusted_close"].pct_change().fillna(0.0).rename("spy_return")


# ----- UMD correlation ---------------------------------------------------


def _strategy_umd_correlation(
    strategy_daily: pd.Series,
    umd_monthly: pd.Series,
) -> float:
    """Aggregate strategy daily returns to monthly, correlate against
    the French UMD series."""
    if strategy_daily.empty or umd_monthly.empty:
        return float("nan")
    monthly = (1.0 + strategy_daily).resample("ME").prod() - 1.0
    aligned = pd.concat(
        [monthly.rename("strategy"), umd_monthly.rename("umd")],
        axis=1,
        join="inner",
    )
    if aligned.empty or len(aligned) < _MIN_OBS_FOR_STD:
        return float("nan")
    return float(aligned["strategy"].corr(aligned["umd"]))


# ----- plots -------------------------------------------------------------


def _write_plots(
    main_results: BacktestResults,
    spy_returns: pd.Series,
    universe_sizes: pd.Series,
    output_dir: Path,
) -> None:
    # Strategy gross vs net (in our setup gross == daily_total_returns
    # before-costs; net is implied by daily_portfolio_value which has
    # cost marks subtracted).
    gross_curve = (1.0 + main_results.daily_total_returns).cumprod()
    net_curve = (
        main_results.daily_portfolio_value / main_results.daily_portfolio_value.iloc[0]
        if not main_results.daily_portfolio_value.empty
        else pd.Series(dtype="float64")
    )
    fig, ax = plt.subplots(figsize=(10, 4))
    if not gross_curve.empty:
        ax.plot(gross_curve.index, gross_curve.values, label="Strategy gross", linewidth=1.4)
        ax.plot(net_curve.index, net_curve.values, label="Strategy net of costs", linewidth=1.4)
    if not spy_returns.empty:
        spy_curve = (1.0 + spy_returns).cumprod()
        ax.plot(spy_curve.index, spy_curve.values, label="SPY", linewidth=1.2, alpha=0.8)
    ax.set_title("Cumulative return (rebased to 1.0)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative return")
    ax.grid(visible=True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(output_dir / "equity_vs_spy.png", dpi=100)
    plt.close(fig)

    # Drawdown
    fig, ax = plt.subplots(figsize=(10, 3))
    if not main_results.daily_portfolio_value.empty:
        peak = main_results.daily_portfolio_value.cummax()
        drawdown = (main_results.daily_portfolio_value - peak) / peak
        ax.fill_between(drawdown.index, drawdown.values, 0, color="red", alpha=0.4)
    ax.set_title("Strategy drawdown (net of costs)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Drawdown")
    ax.grid(visible=True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_dir / "drawdown.png", dpi=100)
    plt.close(fig)

    # Universe size
    fig, ax = plt.subplots(figsize=(10, 3))
    if not universe_sizes.empty:
        ax.plot(universe_sizes.index, universe_sizes.values, marker="o", linewidth=1.2)
    ax.set_title("Universe size at each rebalance")
    ax.set_xlabel("Rebalance date")
    ax.set_ylabel("Securities")
    ax.grid(visible=True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_dir / "universe_size.png", dpi=100)
    plt.close(fig)


# ----- yearly Sharpe -----------------------------------------------------


def _yearly_sharpe(returns: pd.Series) -> pd.DataFrame:
    if returns.empty:
        return pd.DataFrame(columns=["mean", "std", "sharpe", "n_obs"])
    by_year = returns.groupby(returns.index.year)
    rows = []
    for year, daily in by_year:
        if len(daily) < _MIN_OBS_FOR_STD:
            continue
        std = float(daily.std(ddof=1))
        mean = float(daily.mean())
        sharpe = mean / std * (252.0**0.5) if std > 0 else 0.0
        rows.append(
            {
                "year": int(year),
                "mean": mean,
                "std": std,
                "sharpe": sharpe,
                "n_obs": len(daily),
            }
        )
    return pd.DataFrame(rows).set_index("year")


# ----- report ------------------------------------------------------------


def _render_report(
    *,
    main_results: BacktestResults,
    sensitivity: list[CostSensitivityResult],
    spy_returns: pd.Series,
    umd_monthly: pd.Series,
    umd_corr: float,
    args: argparse.Namespace,
    universe_config: UniverseConfig,
) -> str:
    yearly = _yearly_sharpe(main_results.daily_total_returns)
    yearly_md = yearly.to_markdown(floatfmt=".4f") if not yearly.empty else "_(no data)_"

    sensitivity_md = (
        pd.DataFrame(
            [
                {
                    "bps_round_trip": r.bps,
                    "total_return": f"{r.total_return:+.2%}",
                    "annualized_return": f"{r.annualized_return:+.2%}",
                    "sharpe": f"{r.sharpe:.2f}",
                    "max_drawdown": f"{r.max_drawdown:.2%}",
                    "total_costs": f"{r.total_costs:,.0f}",
                }
                for r in sensitivity
            ]
        ).to_markdown(index=False)
        if sensitivity
        else "_(no data)_"
    )

    spy_total = ((1.0 + spy_returns).prod() - 1.0) if not spy_returns.empty else float("nan")
    umd_window = (
        f"{umd_monthly.index.min().date()} -> {umd_monthly.index.max().date()}"
        if not umd_monthly.empty
        else "(unavailable)"
    )

    return f"""# Momentum 12-1 long-only validation

**Window:** {args.start} -> {args.end}
**Initial capital:** {args.initial_capital:,.0f}
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig`

> Universe deviation: `min_market_cap=0` (EDGAR fundamentals not
> backfilled in this run). Filters retained: price >= ${universe_config.min_price:.0f},
> ADV60 >= ${universe_config.min_adv_60d:,.0f}, listing_days >= {universe_config.min_listing_days},
> Common+Preferred only on NYSE / NASDAQ / AMEX. Documented as a
> known deviation; full Russell-N-equivalent run is a follow-up.

## Headline metrics (net of costs)

| Metric                | Value |
| --------------------- | ----- |
| Total return          | {main_results.total_return:+.2%} |
| Annualised return     | {main_results.annualized_return:+.2%} |
| Annualised volatility | {main_results.annualized_volatility:.2%} |
| Sharpe ratio          | {main_results.sharpe_ratio:.2f} |
| Sortino ratio         | {main_results.sortino_ratio:.2f} |
| Max drawdown          | {main_results.max_drawdown:.2%} |
| Calmar ratio          | {main_results.calmar_ratio:.2f} |
| Total costs (USD)     | {main_results.total_costs:,.2f} |
| Avg annual turnover   | {main_results.average_turnover_annual:.2%} |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **{spy_total:+.2%}**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

{yearly_md}

## Universe size over time

![Universe size](universe_size.png)

## French UMD correlation

UMD monthly series window in cache: {umd_window}.

Strategy long-only monthly returns vs UMD monthly returns:
**Pearson correlation = {umd_corr:.3f}**.

> Caveat: the strategy is long-only, so its returns include market
> beta. UMD is a long-short factor; perfect alignment is not
> expected. A future long-short variant of this validation is the
> right place to measure pure-factor correlation.

## Cost sensitivity

{sensitivity_md}

## Files

* `momentum_validation.md` -- this report
* `equity_vs_spy.png` -- strategy gross + net + SPY
* `drawdown.png` -- strategy net drawdown
* `universe_size.png` -- universe member count at each rebalance

## Backfill provenance

* Universe loader: EODHD `/exchange-symbol-list/US` (active + delisted)
* Prices: EODHD `/eod`, `/splits`, `/div` per ticker (vendor
  adjusted_close persisted; self-recompute deferred to Phase 2)
* Risk-free rate: flat {_RF_FALLBACK_ANNUAL:.2%} (FRED not configured
  in this run)
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No pure long-short factor return; reserved for a follow-up.
"""


# ----- French / SPY paths ------------------------------------------------


def _french_cache_dir(settings: object) -> Path:
    """Use the same data/raw root as other vendor caches."""
    parquet_dir = getattr(settings, "parquet_dir", Path("data/parquet"))
    return Path(parquet_dir).parent / "raw" / "french"


# ----- CLI ---------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate Momentum 12-1 long-only against EODHD data."
    )
    parser.add_argument(
        "--start",
        type=date.fromisoformat,
        default=date(2010, 1, 1),
    )
    parser.add_argument(
        "--end",
        type=date.fromisoformat,
        default=date(2024, 12, 31),
    )
    parser.add_argument(
        "--initial-capital",
        type=float,
        default=100_000.0,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_DEFAULT_OUTPUT_DIR,
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
