"""End-to-end validation of a cross-sectional factor in two variants.

Runs **both** long-only top-decile and long-short top/bottom-decile
variants of one factor in one process so the heavy prefetch happens
only once, then writes two parallel validation reports plus a
combined cross-variant summary.

Currently supports two factors via ``--factor``:

* ``momentum`` — Momentum 12-1 (Jegadeesh-Titman / Carhart UMD).
  Report includes French UMD correlation analysis (raw + CAPM-
  residual) as the canonical factor-purity check.
* ``low_vol`` — 252-day realised volatility, sign-flipped so lower
  vol scores higher. Report skips the UMD section (low-vol has no
  comparably canonical Fama-French series at this granularity);
  factor-loading discussion is deferred to the combined report
  that compares against USMV.

Pipeline (per variant):

1. Build the engine: shared UniverseBuilder (top-1000 by mcap with
   10% buffer band; mcap floor live after EDGAR backfill in step 1
   of the roadmap) plus the factor's signal plus the variant's
   portfolio constructor plus default ``TransactionCostConfig``.
2. Run the main backtest, monthly rebalance, 100k initial capital.
3. Run cost sensitivity at 5 / 10 / 20 / 30 bps round-trip.
4. Compute factor-specific correlation analysis (momentum only).
5. Write Markdown report + 3 PNGs + universe_sizes CSV under the
   variant's output dir.

After both variants run, write the cross-variant summary
(``<factor>_strategy_summary.md``).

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
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import sqlalchemy as sa

from equity_research.backtester.costs import (
    CostModelProtocol,
    MCapTieredCostConfig,
    MCapTieredCostModel,
    TransactionCostConfig,
    TransactionCostModel,
)
from equity_research.backtester.engine import (
    BacktestEngine,
    EngineDependencies,
    SignalFn,
)
from equity_research.backtester.rates import MonthlyRateProvider
from equity_research.backtester.results import BacktestResults
from equity_research.backtester.scheduling import BacktestConfig
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.factors.mcap_panel import MCapPanel
from equity_research.data.ingestion.eodhd.storage import (
    PrefetchedPricesStorage,
    PriceHistory,
    PricesStorage,
)
from equity_research.data.storage.models import Security, SecurityTicker
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging, get_logger
from equity_research.portfolio.base import PortfolioConstructor
from equity_research.portfolio.decile import LongOnlyDecile, LongShortDecile
from equity_research.signals.low_vol import LowVol252Prefetched
from equity_research.signals.momentum import Momentum12_1Prefetched
from equity_research.universe.data_access import UniverseDataReaderPrefetched, price_scope
from equity_research.universe.rules import (
    UniverseBuilder,
    UniverseConfig,
)

_log = get_logger(__name__)

_DEFAULT_OUTPUT_ROOT = Path("results")
_MIN_OBS_FOR_STD = 2
_BPS_LEVELS: tuple[float, ...] = (5.0, 10.0, 20.0, 30.0)

# Conventional bar for "the factor is genuinely present in the data":
# long-short Sharpe positive AND raw correlation with the canonical
# factor proxy above this threshold.
_FACTOR_PRESENCE_CORR_THRESHOLD = 0.3


@dataclass
class CostSensitivityResult:
    bps: float
    total_return: float
    annualized_return: float
    sharpe: float
    max_drawdown: float
    total_costs: float


@dataclass
class UmdAnalysis:
    """Two complementary correlations against the French UMD factor.

    ``raw`` is the strategy monthly return correlated directly with
    UMD. For a long-only strategy this is dominated by market beta,
    so the residual is the apples-to-apples read; for a long-short
    market-neutral strategy the raw correlation IS the apples-to-
    apples read because the strategy carries no market beta to
    strip.

    ``residual`` strips market beta first: regress
    ``strategy_excess`` on ``market_excess`` over the window, take
    the residuals, then correlate the residuals with UMD.

    ``alpha_se_monthly``, ``alpha_t_stat`` and the 95% CI bounds
    come from the same CAPM regression as ``market_alpha_monthly``;
    they let the report state whether the realised alpha is
    statistically distinguishable from zero on this sample.
    """

    n_months: int
    raw: float
    residual: float
    market_beta: float
    market_alpha_monthly: float
    alpha_se_monthly: float
    alpha_t_stat: float
    alpha_ci_low_monthly: float
    alpha_ci_high_monthly: float


@dataclass(frozen=True)
class FactorSpec:
    """Identity + signal factory for one factor.

    ``has_umd_analysis`` toggles the French-UMD section in both the
    per-variant report and the cross-variant summary. Today this is
    True for momentum (UMD is the canonical factor proxy) and False
    for low-vol (no equivalent published series at our granularity;
    the combined-report MTUM/USMV comparison serves as the
    factor-loading check there).
    """

    name: str  # CLI flag value
    display_name: str  # report-headline name
    long_only_dir: str
    long_short_dir: str
    long_only_report: str
    long_short_report: str
    summary_filename: str
    has_umd_analysis: bool


_FACTORS: dict[str, FactorSpec] = {
    "momentum": FactorSpec(
        name="momentum",
        display_name="Momentum 12-1",
        long_only_dir="momentum_validation",
        long_short_dir="momentum_long_short_validation",
        long_only_report="momentum_validation.md",
        long_short_report="momentum_long_short_validation.md",
        summary_filename="momentum_strategy_summary.md",
        has_umd_analysis=True,
    ),
    "low_vol": FactorSpec(
        name="low_vol",
        display_name="Low Volatility 252",
        long_only_dir="low_vol_validation",
        long_short_dir="low_vol_long_short_validation",
        long_only_report="low_vol_validation.md",
        long_short_report="low_vol_long_short_validation.md",
        summary_filename="low_vol_strategy_summary.md",
        has_umd_analysis=False,
    ),
}


def _output_suffix(args: argparse.Namespace) -> str:
    """Tag the per-run output directory so the flat-cost / top-1000
    baseline (already in git history) isn't silently overwritten by
    a non-default rerun."""
    parts: list[str] = []
    if args.cost_model != "flat":
        parts.append(args.cost_model)
    if args.max_universe_size != 1000:  # noqa: PLR2004 — script default
        parts.append(f"top{args.max_universe_size}")
    return f"_{'__'.join(parts)}" if parts else ""


CostModelFactory = Callable[[], CostModelProtocol]


def _build_cost_factory(
    *,
    mode: str,
    session: sa.orm.Session,
    prices: PriceHistory,
) -> CostModelFactory:
    """Return a zero-arg factory producing fresh cost-model instances.

    Two modes:

    * ``flat`` — :class:`TransactionCostModel` with default config
      (10 bps round-trip + 50 bps annual borrow). Matches the
      earlier validation runs so the delta is the universe-rule
      change only.
    * ``tiered`` — :class:`MCapTieredCostModel` with the
      user-specified mcap tier table (6/10/20/30 bps round-trip for
      the >$50B / $10B-$50B / $2B-$10B / $1B-$2B buckets). Mcap
      panel is built once here and shared across every cost-model
      instance produced by the factory.
    """
    if mode == "flat":
        def _flat() -> CostModelProtocol:
            return TransactionCostModel()

        return _flat

    if mode == "tiered":
        panel = MCapPanel.build(session=session, storage=prices)
        if panel.is_empty:
            raise RuntimeError(
                "--cost-model tiered requested but the mcap panel is "
                "empty; check that EDGAR shares_outstanding facts have "
                "been backfilled."
            )

        def _lookup(as_of: date, ids: Sequence[int]) -> dict[int, float]:
            return panel.lookup(as_of, list(ids))

        cfg = MCapTieredCostConfig()

        def _tiered() -> CostModelProtocol:
            return MCapTieredCostModel(cfg, mcap_lookup=_lookup)

        return _tiered

    raise ValueError(f"Unknown --cost-model mode: {mode!r}")


def _build_signal(factor: FactorSpec, prices: PriceHistory) -> SignalFn:
    """Construct the prefetched signal for the chosen factor."""
    if factor.name == "momentum":
        return Momentum12_1Prefetched(storage=prices)
    if factor.name == "low_vol":
        return LowVol252Prefetched(storage=prices)
    raise ValueError(f"Unknown factor: {factor.name!r}")


@dataclass
class VariantSpec:
    """Identity and configuration of one strategy variant.

    ``primary_umd_metric`` selects which row in the UMD table the
    report headlines: long-only reads ``residual``, long-short
    reads ``raw`` (it carries no beta to strip).
    """

    label: str  # "long_only" / "long_short" — used for slugs / log keys
    display_name: str  # human-readable (headlines, comparisons)
    output_dir: Path
    constructor: PortfolioConstructor
    primary_umd_metric: str  # "raw" or "residual"
    report_filename: str
    is_market_neutral: bool


@dataclass
class VariantArtifacts:
    """Everything one variant produced for the report + summary."""

    spec: VariantSpec
    main_results: BacktestResults
    sensitivity: list[CostSensitivityResult]
    umd_analysis: UmdAnalysis


def _nan_umd_analysis() -> UmdAnalysis:
    """Empty / unknown analysis used as a placeholder before the real
    one is populated and in the early-exit paths of the analysers."""
    return UmdAnalysis(
        n_months=0,
        raw=float("nan"),
        residual=float("nan"),
        market_beta=float("nan"),
        market_alpha_monthly=float("nan"),
        alpha_se_monthly=float("nan"),
        alpha_t_stat=float("nan"),
        alpha_ci_low_monthly=float("nan"),
        alpha_ci_high_monthly=float("nan"),
    )


# 95% normal-theory critical value for the alpha t-stat. The user
# explicitly asked for a t-stat + 95% CI report; using the conventional
# 1.96 here lets the report state "alpha distinguishable from zero" or
# not without further calibration.
_CI_95_Z = 1.96


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    factor: FactorSpec = _FACTORS[args.factor]
    output_root: Path = args.output_root
    output_root.mkdir(parents=True, exist_ok=True)
    _log.info("validate.factor", factor=factor.name)

    settings = get_settings()

    # Monthly 1-month T-bill from the Ken French library: drives the
    # engine's excess returns and the CAPM regressions below. No
    # fallback — a run without a real RF would misstate every Sharpe.
    rf = MonthlyRateProvider(
        FrenchDataFetcher(cache_dir=settings.french_cache_dir).fetch_rf_monthly()
    )

    # Top-1000 by mcap with a 10% Russell-style buffer band: members
    # who drop just below the cutoff stay in to suppress noise-driven
    # rebalance churn. EDGAR fundamentals were backfilled in step 1
    # (see scripts/resolve_ciks.py + scripts/ingest_edgar.py), so the
    # mcap floor is now live and ranking is on real shares_outstanding
    # x raw close.
    universe_config = UniverseConfig(
        min_price=5.0,
        min_market_cap=args.min_market_cap,
        min_adv_60d=5_000_000.0,
        min_listing_days=252,
        max_universe_size=args.max_universe_size,
        buffer_band_pct=0.10,
    )
    _log.info(
        "validate.universe_rule",
        min_market_cap=universe_config.min_market_cap,
        max_universe_size=universe_config.max_universe_size,
        cost_model=args.cost_model,
    )

    _log.info("validate.start", start=str(args.start), end=str(args.end))

    # When tiered costs or a non-default universe size is in play,
    # tag the output paths so the new run doesn't silently overwrite
    # the flat-cost / top-1000 baseline already in git history.
    suffix = _output_suffix(args)
    specs = [
        VariantSpec(
            label="long_only",
            display_name="Long-only top decile",
            output_dir=output_root / f"{factor.long_only_dir}{suffix}",
            constructor=LongOnlyDecile(),
            primary_umd_metric="residual",
            report_filename=factor.long_only_report,
            is_market_neutral=False,
        ),
        VariantSpec(
            label="long_short",
            display_name="Long-short top/bottom decile",
            output_dir=output_root / f"{factor.long_short_dir}{suffix}",
            constructor=LongShortDecile(),
            primary_umd_metric="raw",
            report_filename=factor.long_short_report,
            is_market_neutral=True,
        ),
    ]

    with session_scope() as session:
        prices = PriceHistory(
            settings.parquet_dir, price_scope(session, universe_config, args.start)
        )
        # Prefetched adapter avoids the per-rebalance per-security
        # parquet open: with 2 variants x 5 backtests x 180 rebalances
        # x ~100..200 weights x 17 year files = millions of parquet
        # opens, the unwrapped storage runs for hours. The adapter
        # loads the prices in scope once and answers from memory.
        cached_storage = PrefetchedPricesStorage(prices)
        _log.info("validate.prices_cached", n_securities=cached_storage.n_cached)

        # Shared across variants: builder (universe membership is
        # variant-agnostic), signal (depends only on prices), SPY.
        builder = UniverseBuilder(
            config=universe_config,
            data=UniverseDataReaderPrefetched(session, prices),
        )
        signal = _build_signal(factor, prices)

        # Mcap panel for the tiered cost model — built once and
        # captured by the closure below. With --cost-model flat we
        # skip the panel build entirely.
        cost_factory = _build_cost_factory(
            mode=args.cost_model,
            session=session,
            prices=prices,
        )

        artifacts: list[VariantArtifacts] = []
        for spec in specs:
            spec.output_dir.mkdir(parents=True, exist_ok=True)
            _log.info("validate.variant.start", variant=spec.label)
            arts = _run_variant(
                spec=spec,
                builder=builder,
                signal=signal,
                cached_storage=cached_storage,
                cost_factory=cost_factory,
                run_cost_sensitivity=(args.cost_model == "flat"),
                rf=rf,
                args=args,
            )
            artifacts.append(arts)

        # Universe sizes (variant-agnostic — same builder, same
        # rebalance dates) and SPY pulled once after both backtests
        # have produced rebalance schedules.
        universe_sizes = _universe_sizes(
            builder, artifacts[0].main_results
        )
        spy_returns = _spy_daily_returns(
            session, PricesStorage(settings.parquet_dir), args.start, args.end
        )

    # French UMD ----------------------------------------------------------
    # Momentum factor: pull the French UMD monthly series and compute
    # raw + CAPM-residual correlations. Low-vol factor: skip — the
    # canonical published low-vol-factor series does not match our
    # universe granularity, and the combined report covers benchmark
    # comparison via MTUM / USMV.
    umd_monthly = pd.Series(dtype="float64", name="umd")
    if factor.has_umd_analysis:
        try:
            umd_monthly = FrenchDataFetcher(cache_dir=settings.french_cache_dir).fetch_umd_monthly()
        except Exception as exc:  # vendor / network / parser failure
            _log.warning("validate.french.fetch_failed", error=str(exc))

    for arts in artifacts:
        if factor.has_umd_analysis:
            arts.umd_analysis = _strategy_umd_analysis(
                arts.main_results.daily_total_returns,
                spy_returns,
                umd_monthly,
                rf=rf,
            )
        else:
            # Compute SPY beta + alpha only; UMD raw/residual stay NaN.
            arts.umd_analysis = _strategy_market_only(
                arts.main_results.daily_total_returns,
                spy_returns,
                rf=rf,
            )

    # Plots + reports ----------------------------------------------------
    long_only, long_short = artifacts[0], artifacts[1]
    for arts, peer in [(long_only, long_short), (long_short, long_only)]:
        _write_plots(arts.main_results, spy_returns, universe_sizes, arts.spec.output_dir)
        if not universe_sizes.empty:
            universe_sizes.to_frame().to_csv(arts.spec.output_dir / "universe_sizes.csv")
        report_path = arts.spec.output_dir / arts.spec.report_filename
        report_path.write_text(
            _render_report(
                factor=factor,
                arts=arts,
                peer=peer,
                spy_returns=spy_returns,
                umd_monthly=umd_monthly,
                universe_sizes=universe_sizes,
                rf=rf,
                args=args,
                universe_config=universe_config,
            ),
            encoding="utf-8",
        )
        _log.info("validate.variant.report", variant=arts.spec.label, path=str(report_path))
        print(f"Validation report written to {report_path}")

    summary_stem = factor.summary_filename.removesuffix(".md")
    summary_path = output_root / f"{summary_stem}{suffix}.md"
    summary_path.write_text(
        _render_combined_summary(
            factor=factor,
            long_only=long_only,
            long_short=long_short,
            spy_returns=spy_returns,
            rf=rf,
            args=args,
        ),
        encoding="utf-8",
    )
    _log.info("validate.summary.written", path=str(summary_path))
    print(f"Combined summary written to {summary_path}")
    return 0


# ----- variant runner ----------------------------------------------------


def _run_variant(
    *,
    spec: VariantSpec,
    builder: UniverseBuilder,
    signal: SignalFn,
    cached_storage: PrefetchedPricesStorage,
    cost_factory: CostModelFactory,
    run_cost_sensitivity: bool,
    rf: MonthlyRateProvider,
    args: argparse.Namespace,
) -> VariantArtifacts:
    """Run the main backtest + cost sensitivity for one variant.

    UMD analysis is filled in later (after the French series is
    fetched) so this function does not need to know about
    ``spy_returns`` or the cache directory.
    """
    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=spec.constructor,
        cost_model=cost_factory(),
        rate_provider=rf,
        prices_storage=cached_storage,
        signal_fn=signal,
    )
    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="monthly"),
        deps=deps,
    )
    main_results = engine.run(
        start=args.start, end=args.end, initial_capital=args.initial_capital
    )
    # Cost-sensitivity sweep is only meaningful with the flat cost
    # config (varying ``cost_bps_round_trip``). The tiered model has
    # a fixed tier table; sensitivity becomes "what would happen if
    # tiers shifted", which is not the question we're answering.
    sensitivity: list[CostSensitivityResult] = []
    if run_cost_sensitivity:
        sensitivity = _run_cost_sensitivity(
            base_deps=deps,
            start=args.start,
            end=args.end,
            initial_capital=args.initial_capital,
            bps_levels=_BPS_LEVELS,
        )
    return VariantArtifacts(
        spec=spec,
        main_results=main_results,
        sensitivity=sensitivity,
        umd_analysis=_nan_umd_analysis(),
    )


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
    """Re-call the builder on each rebalance date, collect the size.

    The turnover-series index comes from a ``dict[date, float]`` in
    the engine, so its dtype is plain ``object`` (datetime.date),
    not ``DatetimeIndex``. We coerce to Timestamp here so the
    Series can be range-sliced and CSV-round-tripped without
    consumers having to handle the date/Timestamp difference.
    """
    if results.turnover_per_rebalance.empty:
        return pd.Series(dtype="int64", name="universe_size")
    sizes: dict[pd.Timestamp, int] = {}
    prev: set[int] | None = None
    for ts in results.turnover_per_rebalance.index:
        d = ts.date() if hasattr(ts, "date") else ts
        members = builder.get_universe(d, previous_universe=prev)
        sizes[pd.Timestamp(d)] = len(members)
        prev = members
    return pd.Series(sizes, name="universe_size", dtype="int64").sort_index()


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


def _strategy_umd_analysis(
    strategy_daily: pd.Series,
    spy_daily: pd.Series,
    umd_monthly: pd.Series,
    *,
    rf: MonthlyRateProvider,
) -> UmdAnalysis:
    """Compute raw and CAPM-residual correlations against UMD.

    Long-only callers care about the residual; long-short callers
    care about the raw. Both are returned so the report can show
    them side by side and explain which one is the apples-to-apples
    read for the variant in question.
    """
    nan = _nan_umd_analysis()
    if strategy_daily.empty or umd_monthly.empty:
        return nan
    strat_m = (1.0 + strategy_daily).resample("ME").prod() - 1.0
    aligned = pd.concat(
        [strat_m.rename("strategy"), umd_monthly.rename("umd")],
        axis=1,
        join="inner",
    )
    if spy_daily.empty:
        # No market series — only raw correlation is computable.
        if len(aligned) < _MIN_OBS_FOR_STD:
            return nan
        return UmdAnalysis(
            n_months=len(aligned),
            raw=float(aligned["strategy"].corr(aligned["umd"])),
            residual=float("nan"),
            market_beta=float("nan"),
            market_alpha_monthly=float("nan"),
            alpha_se_monthly=float("nan"),
            alpha_t_stat=float("nan"),
            alpha_ci_low_monthly=float("nan"),
            alpha_ci_high_monthly=float("nan"),
        )

    spy_m = (1.0 + spy_daily).resample("ME").prod() - 1.0
    aligned = pd.concat(
        [
            strat_m.rename("strategy"),
            spy_m.rename("market"),
            umd_monthly.rename("umd"),
        ],
        axis=1,
        join="inner",
    )
    if len(aligned) < _MIN_OBS_FOR_STD:
        return nan

    rf_monthly = rf.monthly_on(pd.DatetimeIndex(aligned.index))
    strat_excess = aligned["strategy"] - rf_monthly
    market_excess = aligned["market"] - rf_monthly

    # OLS via covariance — beta = cov(s, m) / var(m); alpha = mean(s) - beta * mean(m).
    market_var = float(market_excess.var(ddof=1))
    if market_var == 0.0:
        return nan
    beta = float(strat_excess.cov(market_excess) / market_var)
    alpha = float(strat_excess.mean() - beta * market_excess.mean())
    residual = strat_excess - (alpha + beta * market_excess)
    se, t_stat, ci_low, ci_high = _alpha_significance(residual, alpha)

    return UmdAnalysis(
        n_months=len(aligned),
        raw=float(aligned["strategy"].corr(aligned["umd"])),
        residual=float(residual.corr(aligned["umd"])),
        market_beta=beta,
        market_alpha_monthly=alpha,
        alpha_se_monthly=se,
        alpha_t_stat=t_stat,
        alpha_ci_low_monthly=ci_low,
        alpha_ci_high_monthly=ci_high,
    )


def _alpha_significance(
    residual: pd.Series,
    alpha_monthly: float,
) -> tuple[float, float, float, float]:
    """Standard-error, t-stat and 95% CI for the CAPM alpha.

    Approximation: SE(alpha) ~= std(residual) / sqrt(n). This treats
    the regression standard error of alpha as the residual std (the
    constant column's SE in a simple OLS is close to this when the
    market mean is small relative to its variance, which it is over
    monthly excess returns). For our purpose — flagging whether the
    realised alpha is distinguishable from zero — the approximation
    is fine. A full HC1/Newey-West treatment would only matter if
    we wanted a tight p-value, which is not the decision input
    asked for.
    """
    nan = (float("nan"), float("nan"), float("nan"), float("nan"))
    n = int(residual.notna().sum())
    if n < _MIN_OBS_FOR_STD:
        return nan
    std = float(residual.std(ddof=1))
    if std == 0.0 or not pd.notna(std):
        return nan
    se = std / (n**0.5)
    t_stat = alpha_monthly / se if se > 0 else float("nan")
    ci_low = alpha_monthly - _CI_95_Z * se
    ci_high = alpha_monthly + _CI_95_Z * se
    return se, t_stat, ci_low, ci_high


def _strategy_market_only(
    strategy_daily: pd.Series,
    spy_daily: pd.Series,
    *,
    rf: MonthlyRateProvider,
) -> UmdAnalysis:
    """Compute CAPM beta + alpha vs SPY only.

    Used for factors without a canonical Fama-French series we can
    cite directly (e.g. low-vol). The ``raw`` and ``residual`` UMD
    fields stay NaN; the report renderer detects this and shows a
    simpler "Market-model regression" table instead of the full UMD
    section.
    """
    nan = _nan_umd_analysis()
    if strategy_daily.empty or spy_daily.empty:
        return nan
    strat_m = (1.0 + strategy_daily).resample("ME").prod() - 1.0
    spy_m = (1.0 + spy_daily).resample("ME").prod() - 1.0
    aligned = pd.concat(
        [strat_m.rename("strategy"), spy_m.rename("market")],
        axis=1,
        join="inner",
    )
    if len(aligned) < _MIN_OBS_FOR_STD:
        return nan
    rf_monthly = rf.monthly_on(pd.DatetimeIndex(aligned.index))
    strat_excess = aligned["strategy"] - rf_monthly
    market_excess = aligned["market"] - rf_monthly
    market_var = float(market_excess.var(ddof=1))
    if market_var == 0.0:
        return nan
    beta = float(strat_excess.cov(market_excess) / market_var)
    alpha = float(strat_excess.mean() - beta * market_excess.mean())
    residual = strat_excess - (alpha + beta * market_excess)
    se, t_stat, ci_low, ci_high = _alpha_significance(residual, alpha)
    return UmdAnalysis(
        n_months=len(aligned),
        raw=float("nan"),
        residual=float("nan"),
        market_beta=beta,
        market_alpha_monthly=alpha,
        alpha_se_monthly=se,
        alpha_t_stat=t_stat,
        alpha_ci_low_monthly=ci_low,
        alpha_ci_high_monthly=ci_high,
    )


# ----- plots -------------------------------------------------------------


def _write_plots(
    main_results: BacktestResults,
    spy_returns: pd.Series,
    universe_sizes: pd.Series,
    output_dir: Path,
) -> None:
    # Strategy gross vs net: gross is the pre-cost compounded series
    # (``daily_gross_returns`` from the engine), net is the equity
    # curve rebased to 1.0 at start (``daily_portfolio_value`` is
    # post-cost, with cost marks deducted at each rebalance).
    gross_curve = (
        (1.0 + main_results.daily_gross_returns).cumprod()
        if not main_results.daily_gross_returns.empty
        else pd.Series(dtype="float64")
    )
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

    # Universe size — y-axis auto-scaled to the actual range so
    # small but real dips (e.g. COVID March 2020) are visible
    # rather than swamped by the 0->2400 scale.
    fig, ax = plt.subplots(figsize=(10, 3))
    if not universe_sizes.empty:
        ax.plot(universe_sizes.index, universe_sizes.values, marker="o", linewidth=1.2)
        lo = int(universe_sizes.min())
        hi = int(universe_sizes.max())
        pad = max(int((hi - lo) * 0.1), 10)
        ax.set_ylim(lo - pad, hi + pad)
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


def _costs_description(cost_model: str) -> str:
    """Report header line for the cost model the run actually used."""
    if cost_model == "tiered":
        tiered = MCapTieredCostConfig()
        tiers = " / ".join(f"{t.bps_round_trip:g}" for t in tiered.tiers)
        return (
            f"mcap-tiered `MCapTieredCostConfig` ({tiers} bps round-trip by mcap tier, "
            f"{tiered.short_borrow_bps_annual:g} bps annual short borrow)"
        )
    flat = TransactionCostConfig()
    return (
        f"flat `TransactionCostConfig` ({flat.cost_bps_round_trip:g} bps round-trip, "
        f"{flat.short_borrow_bps_annual:g} bps annual short borrow)"
    )


def _render_report(
    *,
    factor: FactorSpec,
    arts: VariantArtifacts,
    peer: VariantArtifacts,
    spy_returns: pd.Series,
    umd_monthly: pd.Series,
    universe_sizes: pd.Series,
    rf: MonthlyRateProvider,
    args: argparse.Namespace,
    universe_config: UniverseConfig,
) -> str:
    spec = arts.spec
    main_results = arts.main_results
    rf_mean_annual = float(rf.get_rates(args.start, args.end).mean())

    yearly = _yearly_sharpe(main_results.daily_total_returns)
    yearly_md = yearly.to_markdown(floatfmt=".4f") if not yearly.empty else "_(no data)_"

    sensitivity_md = _format_sensitivity(arts.sensitivity)

    spy_total = ((1.0 + spy_returns).prod() - 1.0) if not spy_returns.empty else float("nan")
    universe_block = _format_universe_block(universe_sizes)
    peer_compare_block = _format_peer_compare_block(arts, peer, spy_returns, factor)

    exposure_line = (
        f"Gross exposure: {spec.constructor.gross_exposure:.0%}, "
        f"net exposure: {spec.constructor.net_exposure:+.0%}."
    )

    factor_section = _format_factor_section(arts, spec, factor, umd_monthly)
    return f"""# {factor.display_name} {spec.display_name} validation

**Window:** {args.start} -> {args.end}
**Initial capital:** {args.initial_capital:,.0f}
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** {_costs_description(args.cost_model)}

{exposure_line}

> Universe: top-{universe_config.max_universe_size} by market cap
> with {universe_config.buffer_band_pct:.0%} buffer band. Hard filters:
> price >= ${universe_config.min_price:.0f},
> ADV60 >= ${universe_config.min_adv_60d:,.0f},
> mcap >= ${universe_config.min_market_cap:,.0f},
> listing_days >= {universe_config.min_listing_days},
> common stock on NYSE / NASDAQ / AMEX.
> Market cap = EDGAR shares_outstanding x raw close at t-1.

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

{universe_block}

Raw counts also exported to `universe_sizes.csv` alongside this report.

{factor_section}

## Cost sensitivity

{sensitivity_md}

{peer_compare_block}

## Files

* `{spec.report_filename}` -- this report
* `equity_vs_spy.png` -- strategy gross + net + SPY
* `drawdown.png` -- strategy net drawdown
* `universe_size.png` -- universe member count at each rebalance
* `universe_sizes.csv` -- raw rebalance-date -> count series

## Backfill provenance

* Universe loader: EODHD `/exchange-symbol-list/US` (active + delisted)
* Prices: EODHD `/eod`, `/splits`, `/div` per ticker (vendor
  adjusted_close persisted; self-recompute deferred to Phase 2)
* Risk-free rate: Ken French `RF` (1-month T-bill, monthly), mean
  {rf_mean_annual:.2%} p.a. over the window
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
"""


def _format_sensitivity(sensitivity: list[CostSensitivityResult]) -> str:
    if not sensitivity:
        return "_(no data)_"
    df = pd.DataFrame(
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
    )
    return str(df.to_markdown(index=False))


def _format_factor_section(
    arts: VariantArtifacts,
    spec: VariantSpec,
    factor: FactorSpec,
    umd_monthly: pd.Series,
) -> str:
    """The factor-specific block of the per-variant report.

    Momentum: French UMD table + interpretive paragraph.
    Low-vol: a smaller "Market-model regression vs SPY" block — beta
    + monthly alpha; the canonical low-vol factor comparison is
    deferred to the combined report (MTUM/USMV side-by-side).
    """
    if factor.has_umd_analysis:
        umd_window = (
            f"{umd_monthly.index.min().date()} -> {umd_monthly.index.max().date()}"
            if not umd_monthly.empty
            else "(unavailable)"
        )
        body = _format_umd_block(arts.umd_analysis, spec)
        return (
            "## French UMD correlation\n"
            "\n"
            f"UMD monthly series window in cache: {umd_window}.\n"
            "\n"
            f"Aligned months in this run: **{arts.umd_analysis.n_months}**.\n"
            "\n"
            f"{body}"
        )
    # No canonical factor series — show the market regression alone.
    analysis = arts.umd_analysis
    return (
        "## Market-model regression vs SPY\n"
        "\n"
        f"Aligned months in this run: **{analysis.n_months}**.\n"
        "\n"
        "| Measure | Value |\n"
        "| --- | --- |\n"
        f"| Strategy market beta (vs SPY)        | {analysis.market_beta:+.3f} |\n"
        f"| Strategy alpha (monthly, vs SPY)     | {analysis.market_alpha_monthly:+.4f} |\n"
        f"| Alpha SE (monthly)                   | {analysis.alpha_se_monthly:.4f} |\n"
        f"| Alpha t-stat                         | {analysis.alpha_t_stat:+.2f} |\n"
        f"| Alpha 95% CI (monthly)               | "
        f"[{analysis.alpha_ci_low_monthly:+.4f}, {analysis.alpha_ci_high_monthly:+.4f}] |\n"
        f"| Alpha 95% CI (annualised, x12)       | "
        f"[{analysis.alpha_ci_low_monthly * 12.0:+.2%}, "
        f"{analysis.alpha_ci_high_monthly * 12.0:+.2%}] |\n"
        "\n"
        "**Statistical-significance read:** a t-stat with absolute "
        "value above 2 is the conventional bar for \"alpha is "
        "distinguishable from zero on this sample\". The 95% CI for "
        "the annualised alpha shows the practical-significance "
        "range — a CI spanning zero means the realised alpha is "
        "indistinguishable from noise.\n"
        "\n"
        "Factor-loading vs the canonical low-vol benchmark (USMV) is "
        "deferred to the combined-portfolio report, where the "
        "factor-ETF correlations are computed alongside the momentum + "
        "low-vol blend."
    )


def _format_umd_block(analysis: UmdAnalysis, spec: VariantSpec) -> str:
    """UMD section — variant-aware narrative.

    For long-only the residual is the apples-to-apples read; for
    long-short the raw IS the apples-to-apples read because the
    strategy carries no market beta to strip.
    """
    if spec.is_market_neutral:
        narrative = (
            "This variant is market-neutral by construction (gross 200%, "
            "net 0%), so the **raw** correlation against UMD is the "
            "apples-to-apples factor-purity read. The residual row is "
            "shown for cross-reference; the regression beta is small "
            "(by construction) and the residual correlation should "
            "track the raw correlation closely."
        )
    else:
        narrative = (
            "The **raw** correlation is the apples-to-oranges number: a "
            "long-only momentum portfolio runs ~1.0 beta to the market, "
            "and the market itself is weakly negatively correlated with "
            "UMD over most samples, so a low or slightly negative raw "
            "correlation here is mechanical, not a bug. The **residual** "
            "correlation strips that market beta out and is the apples-"
            "to-apples factor-purity read for this variant."
        )
    return (
        "| Measure | Value |\n"
        "| --- | --- |\n"
        f"| Raw Pearson(strategy, UMD)              | {analysis.raw:+.3f} |\n"
        f"| Residual Pearson(strategy - beta*MKT, UMD) | {analysis.residual:+.3f} |\n"
        f"| Strategy market beta (vs SPY)           | {analysis.market_beta:+.3f} |\n"
        f"| Strategy alpha (monthly, vs SPY)        | {analysis.market_alpha_monthly:+.4f} |\n"
        f"| Alpha SE (monthly)                      | {analysis.alpha_se_monthly:.4f} |\n"
        f"| Alpha t-stat                            | {analysis.alpha_t_stat:+.2f} |\n"
        f"| Alpha 95% CI (annualised)               | "
        f"[{analysis.alpha_ci_low_monthly * 12.0:+.2%}, "
        f"{analysis.alpha_ci_high_monthly * 12.0:+.2%}] |\n"
        "\n"
        f"{narrative}"
    )


def _side_by_side_rows(
    a: VariantArtifacts,
    b: VariantArtifacts,
    spy_total: float,
    spy_ann: float,
    factor: FactorSpec,
) -> list[tuple[str, str, str, str]]:
    """The shared backing data for side-by-side comparisons.

    Both the in-report peer table and the combined summary table
    pull from this so the two stay perfectly aligned and any new
    metric is added in exactly one place.

    The UMD-correlation rows are omitted for factors that did not
    run a UMD analysis (low-vol), keeping the table free of NaN
    cells that would mislead a casual reader.
    """
    rows: list[tuple[str, str, str, str]] = [
        ("Total return", f"{a.main_results.total_return:+.2%}",
         f"{b.main_results.total_return:+.2%}", f"{spy_total:+.2%}"),
        ("Annualised return", f"{a.main_results.annualized_return:+.2%}",
         f"{b.main_results.annualized_return:+.2%}", f"{spy_ann:+.2%}"),
        ("Annualised vol", f"{a.main_results.annualized_volatility:.2%}",
         f"{b.main_results.annualized_volatility:.2%}", "-"),
        ("Sharpe ratio", f"{a.main_results.sharpe_ratio:.2f}",
         f"{b.main_results.sharpe_ratio:.2f}", "-"),
        ("Sortino ratio", f"{a.main_results.sortino_ratio:.2f}",
         f"{b.main_results.sortino_ratio:.2f}", "-"),
        ("Max drawdown", f"{a.main_results.max_drawdown:.2%}",
         f"{b.main_results.max_drawdown:.2%}", "-"),
        ("Calmar ratio", f"{a.main_results.calmar_ratio:.2f}",
         f"{b.main_results.calmar_ratio:.2f}", "-"),
        ("Avg annual turnover", f"{a.main_results.average_turnover_annual:.2%}",
         f"{b.main_results.average_turnover_annual:.2%}", "-"),
        ("Total costs (USD)", f"{a.main_results.total_costs:,.0f}",
         f"{b.main_results.total_costs:,.0f}", "-"),
    ]
    if factor.has_umd_analysis:
        rows.extend([
            ("UMD raw correlation", f"{a.umd_analysis.raw:+.3f}",
             f"{b.umd_analysis.raw:+.3f}", "-"),
            ("UMD residual correlation", f"{a.umd_analysis.residual:+.3f}",
             f"{b.umd_analysis.residual:+.3f}", "-"),
        ])
    rows.extend([
        ("Market beta vs SPY", f"{a.umd_analysis.market_beta:+.3f}",
         f"{b.umd_analysis.market_beta:+.3f}", "-"),
        ("Monthly alpha vs SPY", f"{a.umd_analysis.market_alpha_monthly:+.4f}",
         f"{b.umd_analysis.market_alpha_monthly:+.4f}", "-"),
        ("Alpha t-stat", f"{a.umd_analysis.alpha_t_stat:+.2f}",
         f"{b.umd_analysis.alpha_t_stat:+.2f}", "-"),
    ])
    return rows


def _format_side_by_side_table(
    long_only: VariantArtifacts,
    long_short: VariantArtifacts,
    spy_total: float,
    spy_ann: float,
    factor: FactorSpec,
) -> str:
    rows = _side_by_side_rows(long_only, long_short, spy_total, spy_ann, factor)
    body = "\n".join(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |" for r in rows)
    return (
        f"| Metric | {long_only.spec.display_name} | "
        f"{long_short.spec.display_name} | SPY |\n"
        "| --- | ---: | ---: | ---: |\n"
        f"{body}"
    )


def _format_peer_compare_block(
    arts: VariantArtifacts,
    peer: VariantArtifacts,
    spy_returns: pd.Series,
    factor: FactorSpec,
) -> str:
    """Side-by-side comparison against the other variant.

    Same window, same universe, same signal — only the portfolio
    construction differs. The summary file at the parent directory
    builds on this with the decomposition narrative; this block
    is the raw side-by-side table.
    """
    spy_total = ((1.0 + spy_returns).prod() - 1.0) if not spy_returns.empty else float("nan")
    spy_ann = (
        (1.0 + spy_returns).prod() ** (252.0 / len(spy_returns)) - 1.0
        if len(spy_returns) > 1
        else float("nan")
    )

    rows = _side_by_side_rows(arts, peer, spy_total, spy_ann, factor)
    body = "\n".join(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |" for r in rows)
    return (
        f"## vs {peer.spec.display_name} variant\n"
        "\n"
        f"| Metric | This ({arts.spec.display_name}) | "
        f"Peer ({peer.spec.display_name}) | SPY |\n"
        "| --- | ---: | ---: | ---: |\n"
        f"{body}\n"
        "\n"
        f"See `../{factor.summary_filename}` for the cross-variant "
        "decomposition (how much of long-only outperformance came "
        "from market beta vs alpha) and the multi-strategy fit "
        "discussion."
    )


def _format_universe_block(universe_sizes: pd.Series) -> str:
    """Inline summary explaining the universe-size trajectory.

    Specifically called out: whether the COVID-March-2020 dip is
    visible, and what the running min/max/end counts are. This
    answers the "no 2020 crash dip" perception that the un-zoomed
    plot can produce when y-axis spans 0 -> 2400.
    """
    if universe_sizes.empty:
        return "_(no rebalance dates in window — universe series is empty)_"
    lo = int(universe_sizes.min())
    hi = int(universe_sizes.max())
    first = int(universe_sizes.iloc[0])
    last = int(universe_sizes.iloc[-1])
    lines = [
        f"Min / max / first / last membership over the window: "
        f"**{lo} / {hi} / {first} / {last}**.",
    ]

    # March 2020 specifically: the universe filter rests on
    # ``close_t-1 >= $5`` and ``ADV60 >= $5M``. ADV60 spiked during
    # the COVID volatility surge, partially masking the price-floor
    # cull. Quote the actual numbers around that month if present.
    covid_window = universe_sizes.loc[
        (universe_sizes.index >= "2020-01-01") & (universe_sizes.index <= "2020-06-30")
    ]
    if not covid_window.empty:
        rows = [f"{ts.date()}: {int(v)}" for ts, v in covid_window.items()]
        lines.append("")
        lines.append("COVID window (Jan -> Jun 2020):")
        lines.append("")
        lines.extend(f"* {row}" for row in rows)
        lines.append("")
        lines.append(
            "Top-1000-by-mcap universes are dominated by names whose "
            "market cap stays comfortably above the $1B floor through "
            "the COVID drawdown, so the dip magnitude is small even "
            "with the mcap filter live. The 10% buffer band also "
            "keeps marginal members in across the trough rather than "
            "letting them churn out and back in."
        )
    return "\n".join(lines)


# ----- combined cross-variant summary ------------------------------------


def _render_combined_summary(
    *,
    factor: FactorSpec,
    long_only: VariantArtifacts,
    long_short: VariantArtifacts,
    spy_returns: pd.Series,
    rf: MonthlyRateProvider,
    args: argparse.Namespace,
) -> str:
    """Cross-variant interpretation: beta-vs-alpha split, factor
    presence, and multi-strategy fit.

    Decomposition is from the long-only CAPM regression already
    computed in :func:`_strategy_umd_analysis`:
    ``long_only_excess ~ beta * market_excess + alpha``. The
    market-portion of long-only annualised return is approximately
    ``beta * SPY_excess_annualised``; the residual annualised
    return is the alpha component.
    """
    spy_total = ((1.0 + spy_returns).prod() - 1.0) if not spy_returns.empty else float("nan")
    spy_ann = (
        (1.0 + spy_returns).prod() ** (252.0 / len(spy_returns)) - 1.0
        if len(spy_returns) > 1
        else float("nan")
    )

    lo_ann = long_only.main_results.annualized_return
    ls_ann = long_short.main_results.annualized_return
    beta = long_only.umd_analysis.market_beta
    rf_ann = float(rf.get_rates(args.start, args.end).mean())

    # Approximate beta-vs-alpha split for the long-only headline.
    # Treat SPY excess return as the market premium proxy.
    if pd.notna(beta) and pd.notna(spy_ann):
        market_premium_ann = spy_ann - rf_ann
        beta_contribution = beta * market_premium_ann + rf_ann
        alpha_contribution = lo_ann - beta_contribution
    else:
        beta_contribution = float("nan")
        alpha_contribution = float("nan")

    # Precompute the percentage attributions so f-string lines stay
    # readable (and ruff stops complaining about nested quotes).
    nan = float("nan")
    beta_pct = (beta_contribution / lo_ann * 100.0) if lo_ann != 0 else nan
    alpha_pct = (alpha_contribution / lo_ann * 100.0) if lo_ann != 0 else nan
    market_premium_excess = spy_ann - rf_ann if pd.notna(spy_ann) else nan
    beta_excess_contribution = beta_contribution - rf_ann if pd.notna(beta_contribution) else nan

    # Factor-presence check: only meaningful when we have a UMD
    # series to correlate against. For other factors, just gate on
    # long-short Sharpe > 0.
    has_umd = factor.has_umd_analysis and pd.notna(long_short.umd_analysis.raw)
    if has_umd:
        factor_present = (
            long_short.main_results.sharpe_ratio > 0.0
            and long_short.umd_analysis.raw > _FACTOR_PRESENCE_CORR_THRESHOLD
        )
        factor_present_text = (
            "**Yes.** Long-short Sharpe is positive and raw correlation "
            "with French UMD exceeds 0.3, the conventional bar for "
            "saying a factor is genuinely present in the data."
            if factor_present
            else "**Mixed.** Long-short Sharpe and UMD raw correlation "
                 "do not jointly clear the conventional bar (Sharpe > 0 "
                 "and corr > 0.3). Re-examine the universe or signal "
                 "before concluding the factor is absent."
        )
    else:
        factor_present_text = (
            f"**Sharpe-only read:** long-short net Sharpe is "
            f"**{long_short.main_results.sharpe_ratio:.2f}**. A canonical "
            f"published factor series for {factor.display_name} is not "
            "wired in here; the combined-portfolio report compares "
            "against the relevant factor ETF (e.g. USMV for low-vol)."
        )

    return f"""# {factor.display_name} strategy summary (long-only vs long-short)

**Window:** {args.start} -> {args.end}
**Initial capital:** {args.initial_capital:,.0f}
**Universe & costs:** identical across variants (see individual reports).
**Variant difference:** portfolio constructor only.

## Side-by-side metrics (net of costs)

{_format_side_by_side_table(long_only, long_short, spy_total, spy_ann, factor)}

## Beta vs alpha decomposition (long-only)

CAPM regression on monthly returns: ``long_only_excess = alpha + beta * SPY_excess + noise``.

| Source | Annualised contribution |
| --- | ---: |
| Risk-free rate (mean) | {rf_ann:+.2%} |
| Beta x premium ({beta:+.2f} x {market_premium_excess:+.2%}) | {beta_excess_contribution:+.2%} |
| **Beta-driven total ({beta:+.2f} beta)** | **{beta_contribution:+.2%}** |
| Alpha (residual) | {alpha_contribution:+.2%} |
| Long-only realised annualised return | {lo_ann:+.2%} |

Interpretation: roughly **{beta_pct:.0f}%** of the long-only
headline came from market beta (the strategy is {beta:+.2f}-beta
to SPY); the remaining **{alpha_pct:.0f}%** is the per-year alpha
component.

The long-short variant earns its return from pure factor exposure
(market beta is ~{long_short.umd_analysis.market_beta:+.2f} by construction). Its
annualised return of **{ls_ann:+.2%}** is therefore a much closer
read on the standalone alpha the momentum signal can capture, net
of the spread + 50 bps annual borrow drag on the short leg.

## Focus-question answers

### 1. Is the {factor.display_name} factor genuinely present?

{factor_present_text}

* Long-short Sharpe (net of costs): **{long_short.main_results.sharpe_ratio:.2f}**
* Long-short raw corr with UMD: **{long_short.umd_analysis.raw:+.3f}**
* Long-short annualised return: **{ls_ann:+.2%}**
* Long-only residual corr with UMD: **{long_only.umd_analysis.residual:+.3f}**

### 2. How much of long-only outperformance came from beta vs alpha?

The CAPM decomposition above attributes **{beta_pct:.0f}%** of
the long-only return to market beta (loading of {beta:+.2f} on
SPY excess) and **{alpha_pct:.0f}%** to residual alpha. The
long-short realisation of **{ls_ann:+.2%} annualised** is an
independent read on roughly the same alpha component, with a
different cost profile (gross 200%, full short borrow charge).

### 3. Long-short for a multi-strategy portfolio?

A multi-strategy book typically gets its market exposure from a
beta-1 sleeve elsewhere; a momentum allocation in that context
should ideally contribute **alpha that does not duplicate market
exposure** the rest of the book already carries. The long-short
variant fits that role:

* Net market exposure ~0 by construction.
* Annualised vol **{long_short.main_results.annualized_volatility:.2%}** vs long-only
  **{long_only.main_results.annualized_volatility:.2%}** — meaningfully lower drawdown risk
  in a portfolio context.
* Max drawdown **{long_short.main_results.max_drawdown:.2%}** vs long-only
  **{long_only.main_results.max_drawdown:.2%}**.
* Headline Sharpe **{long_short.main_results.sharpe_ratio:.2f}** is generally lower than
  long-only **{long_only.main_results.sharpe_ratio:.2f}** because the long-only number
  banks the equity risk premium SPY itself collected over this
  window; for a sleeve sized by allocator risk budget rather than
  notional, the long-short Sharpe is the relevant comparison.

For a stand-alone allocation (where market exposure is the goal),
long-only wins on Sharpe because it captures both the equity risk
premium and the momentum tilt. For a sleeve in a multi-strategy
book the long-short is the cleaner factor exposure.

## Files

* `{factor.long_only_dir}/{factor.long_only_report}` -- long-only report
* `{factor.long_short_dir}/{factor.long_short_report}` -- long-short report
* `{factor.summary_filename}` -- this file

## What is intentionally not in this summary

* No multi-factor combinations -- single-factor study.
* No walk-forward; both variants are single-window backtests.
* No allocation sizing recommendations; sizing depends on the
  allocator's risk budget and is out of scope for a factor study.
"""


# ----- CLI ---------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Validate a cross-sectional factor (long-only + long-short) on EODHD "
            "data. Default window is 2014-2024 because EDGAR XBRL coverage was "
            "still phasing in for many issuers in 2010-2013 — see the step-1 "
            "delta report for the rationale."
        ),
    )
    parser.add_argument(
        "--factor",
        choices=sorted(_FACTORS.keys()),
        default="momentum",
        help="Cross-sectional factor signal to validate.",
    )
    parser.add_argument(
        "--start",
        type=date.fromisoformat,
        default=date(2014, 1, 1),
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
        "--output-root",
        type=Path,
        default=_DEFAULT_OUTPUT_ROOT,
    )
    parser.add_argument(
        "--cost-model",
        choices=("flat", "tiered"),
        default="flat",
        help=(
            "flat = 10 bps round-trip on every name (matches step-1 baseline). "
            "tiered = mcap-tier table (6/10/20/30 bps for >$50B / $10B-$50B / "
            "$2B-$10B / $1B-$2B buckets); requires EDGAR shares_outstanding "
            "to be backfilled."
        ),
    )
    parser.add_argument(
        "--max-universe-size",
        type=int,
        default=1000,
        help="Top-N by market cap. Step-2 large-cap-only check uses 200.",
    )
    parser.add_argument(
        "--min-market-cap",
        type=float,
        default=1_000_000_000.0,
        help="Mcap floor (USD). The universe builder enforces this in addition "
             "to the top-N cap.",
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
