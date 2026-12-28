"""Combined 50/50 momentum + low-vol portfolio backtest.

Construction (per user spec 2026-05-14):

* Two independent long-only top-decile sleeves: momentum 12-1 and
  low-vol 252. Same monthly rebalance, same top-1000-by-mcap universe,
  same default cost config.
* Capital is reset to 50/50 between sleeves **on every monthly
  rebalance date** — not daily. Between rebalances each sleeve
  compounds its own daily return and the sleeve-to-sleeve weight
  drifts away from 0.5/0.5 (this is faithful to what a retail
  investor with two ETF-like sleeves would actually experience).
* The reset on each rebalance date incurs a **sleeve-to-sleeve
  transfer cost**: the dollars that need to move from the winning
  sleeve to the laggard pay the round-trip spread (10 bps by
  default). This is in addition to the per-sleeve rebalance costs
  the engine already deducts inside each ``BacktestResults``.

The decision question is whether **adding the momentum sleeve to a
low-vol-only book improves the combined risk-adjusted return** —
i.e. is combined Sharpe > low-vol-standalone Sharpe? The report
answers this directly alongside the standard side-by-side and
factor-ETF comparison.

Weights inside each sleeve (``--weighting``) are equal by default.
``cap`` weighs the same picks by market cap. Protocol for that variant,
fixed on 2026-12-22 before its first run:

* Why: in 2014-2024 the value-weighted half-and-half of the Ken French
  library had a Sharpe of 0.82 and ours, equal-weighted, 0.68 (monthly).
  The weights are the most visible difference.
* One run: tiered costs, top-1000, 2014-2024, whole issuers' caps split
  between their share classes. No cap on a single name, no other blend.
* The result is the combined book, always invested, against SPY, judged
  by ``validate_timing.judge``: a higher annual return, or a Sharpe at
  least as high with a drawdown smaller than both SPY's and that of the
  SPY + T-bill mix of the same volatility. The sleeves and the timed
  versions are shown for context and do not count as a pass.

``--hold-deciles 2`` sells a name only when it leaves the top two deciles
of the signal, not as soon as it leaves the top one. The protocol for that
variant is in ``validate_holding_buffer.py``.

Outputs (under ``results/momentum_lowvol_combined/``):
* ``momentum_lowvol_combined.md`` — the report
* ``equity_combined.png`` — combined gross + net + each sleeve + SPY
  + MTUM + USMV cumulative-return chart
* ``drawdown_combined.png`` — combined net drawdown
* ``sleeve_weights.png`` — drift of the sleeve weights over time
  (reset to 0.5/0.5 on each monthly rebalance)
* ``daily_returns.csv`` — net daily returns of both sleeves and the
  combined book, the input of ``validate_timing.py``
* ``gross_returns.csv`` — the same before all costs
* ``trading.csv`` — turnover, number of names and commission of both
  sleeves at each rebalance; with the gross returns, the input of
  ``validate_holding_buffer.py``

Prerequisites:

* CIK + EDGAR backfill complete (see scripts/resolve_ciks.py,
  scripts/ingest_edgar.py).
* MTUM + USMV seeded and priced (see scripts/seed_factor_etfs.py
  then ``ingest_eodhd --mode prices --ticker {MTUM,USMV}``).
* The two factor signals validated standalone (validate_factor.py).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import sqlalchemy as sa

from equity_research.backtester.costs import (
    CostModelProtocol,
    MCapLookup,
    MCapTieredCostConfig,
    MCapTieredCostModel,
    TransactionCostModel,
)
from equity_research.backtester.engine import (
    BacktestEngine,
    EngineDependencies,
    SignalFn,
)
from equity_research.backtester.rates import MonthlyRateProvider, daily_excess_returns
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
from equity_research.portfolio.decile import CapWeightedLongOnlyDecile, LongOnlyDecile
from equity_research.signals.low_vol import LowVol252Prefetched
from equity_research.signals.momentum import Momentum12_1Prefetched
from equity_research.universe.data_access import UniverseDataReaderPrefetched, price_scope
from equity_research.universe.rules import UniverseBuilder, UniverseConfig

_log = get_logger(__name__)

DAILY_RETURNS_FILE = "daily_returns.csv"
GROSS_RETURNS_FILE = "gross_returns.csv"
TRADING_FILE = "trading.csv"
_MIN_OBS_FOR_STD = 2
_TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True, slots=True)
class SleeveSummary:
    """One sleeve's standalone metrics (the long-only top-decile run
    of one factor, after its own per-rebalance costs)."""

    name: str
    total_return: float
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float
    max_drawdown: float


@dataclass(frozen=True, slots=True)
class CombinedSeries:
    """Daily series produced by the 50/50 sleeve combiner.

    ``net_returns`` includes both sleeves' internal rebalance costs
    and the sleeve-to-sleeve transfer cost on monthly resets.
    ``equity_curve`` is the dollar value of the combined book.
    ``m_weight`` / ``lv_weight`` are the dynamic weights — they drift
    between rebalances and snap back to 0.5 at each monthly reset.
    """

    net_returns: pd.Series
    equity_curve: pd.Series
    m_weight: pd.Series
    lv_weight: pd.Series
    sleeve_transfer_cost_total: float
    n_rebalances: int


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    output_dir: Path = args.output_dir or _default_output_dir(args)
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)

    # Monthly 1-month T-bill from the Ken French library; no fallback.
    rf = MonthlyRateProvider(
        FrenchDataFetcher(cache_dir=settings.french_cache_dir).fetch_rf_monthly()
    )

    universe_config = UniverseConfig(
        min_price=5.0,
        min_market_cap=args.min_market_cap,
        min_adv_60d=5_000_000.0,
        min_listing_days=252,
        max_universe_size=args.max_universe_size,
        buffer_band_pct=0.10,
    )
    _log.info(
        "combined.universe_rule",
        min_market_cap=universe_config.min_market_cap,
        max_universe_size=universe_config.max_universe_size,
        cost_model=args.cost_model,
    )

    with session_scope() as session:
        prices = PriceHistory(
            settings.parquet_dir, price_scope(session, universe_config, args.start)
        )
        cached_storage = PrefetchedPricesStorage(prices)
        _log.info("combined.prices_cached", n_securities=cached_storage.n_cached)
        builder = UniverseBuilder(
            config=universe_config,
            data=UniverseDataReaderPrefetched(session, prices),
        )
        momentum_signal = Momentum12_1Prefetched(storage=prices)
        low_vol_signal = LowVol252Prefetched(storage=prices)

        market_caps = cache(lambda: _load_market_caps(session, prices))
        cost_factory = _build_cost_factory(mode=args.cost_model, market_caps=market_caps)
        portfolio = _build_portfolio(args=args, session=session, market_caps=market_caps)

        _log.info("combined.sleeve.start", sleeve="momentum")
        m_results = _run_sleeve(
            builder=builder,
            signal=momentum_signal,
            cached_storage=cached_storage,
            portfolio=portfolio,
            cost_factory=cost_factory,
            rf=rf,
            args=args,
        )
        _log.info("combined.sleeve.start", sleeve="low_vol")
        lv_results = _run_sleeve(
            builder=builder,
            signal=low_vol_signal,
            cached_storage=cached_storage,
            portfolio=portfolio,
            cost_factory=cost_factory,
            rf=rf,
            args=args,
        )

        spy_returns = _etf_daily_returns(session, storage, "SPY", args.start, args.end)
        mtum_returns = _etf_daily_returns(session, storage, "MTUM", args.start, args.end)
        usmv_returns = _etf_daily_returns(session, storage, "USMV", args.start, args.end)

    combined = _combine_sleeves(
        m_results=m_results,
        lv_results=lv_results,
        initial_capital=args.initial_capital,
        sleeve_transfer_bps=args.sleeve_transfer_bps,
    )

    _write_plots(
        combined=combined,
        m_results=m_results,
        lv_results=lv_results,
        spy_returns=spy_returns,
        mtum_returns=mtum_returns,
        usmv_returns=usmv_returns,
        output_dir=output_dir,
    )
    m_gross, lv_gross = before_costs(m_results), before_costs(lv_results)
    combined_gross = _combine_sleeves(
        m_results=m_gross,
        lv_results=lv_gross,
        initial_capital=args.initial_capital,
        sleeve_transfer_bps=0.0,
    )
    for file_name, momentum, low_vol, blend in (
        (DAILY_RETURNS_FILE, m_results, lv_results, combined),
        (GROSS_RETURNS_FILE, m_gross, lv_gross, combined_gross),
    ):
        pd.DataFrame(
            {
                "momentum": momentum.daily_total_returns,
                "low_vol": low_vol.daily_total_returns,
                "combined": blend.net_returns,
            }
        ).to_csv(output_dir / file_name, index_label="date")
    trading_log({"momentum": m_results, "low_vol": lv_results}).to_csv(
        output_dir / TRADING_FILE, index_label="date"
    )
    report_path = output_dir / "momentum_lowvol_combined.md"
    report_path.write_text(
        _render_report(
            combined=combined,
            m_results=m_results,
            lv_results=lv_results,
            spy_returns=spy_returns,
            mtum_returns=mtum_returns,
            usmv_returns=usmv_returns,
            rf=rf,
            args=args,
            universe_config=universe_config,
        ),
        encoding="utf-8",
    )
    _log.info("combined.report.written", path=str(report_path))
    print(f"Combined report written to {report_path}")
    return 0


# ----- sleeve runner -----------------------------------------------------


CostModelFactory = Callable[[], CostModelProtocol]


def _default_output_dir(args: argparse.Namespace) -> Path:
    parts = ["momentum_lowvol_combined"]
    if args.cost_model != "flat":
        parts.append(args.cost_model)
    if args.max_universe_size != 1000:  # noqa: PLR2004 — script default
        parts.append(f"top{args.max_universe_size}")
    if args.weighting != "equal":
        parts.append(f"{args.weighting}_weighted")
    if args.hold_deciles != 1:
        parts.append(f"hold{args.hold_deciles}")
    return Path("results") / "_".join(parts)


def _load_market_caps(session: sa.orm.Session, prices: PriceHistory) -> MCapLookup:
    panel = MCapPanel.build(session=session, storage=prices)
    if panel.is_empty:
        raise RuntimeError("tiered costs and cap weights need market caps, but the panel is empty")
    return lambda as_of, security_ids: panel.lookup(as_of, list(security_ids))


def _build_portfolio(
    *, args: argparse.Namespace, session: sa.orm.Session, market_caps: Callable[[], MCapLookup]
) -> PortfolioConstructor:
    if args.weighting == "equal":
        return LongOnlyDecile(hold_deciles=args.hold_deciles)
    issuers = session.execute(
        sa.select(Security.security_id, Security.cik).where(Security.cik.is_not(None))
    )
    return CapWeightedLongOnlyDecile(
        market_caps=market_caps(),
        issuer_by_id={security_id: cik for security_id, cik in issuers if cik is not None},
        hold_deciles=args.hold_deciles,
    )


def _build_cost_factory(*, mode: str, market_caps: Callable[[], MCapLookup]) -> CostModelFactory:
    """Same shape as :func:`scripts.validate_factor._build_cost_factory`.

    Returns a zero-arg factory; ``flat`` reuses the engine default
    config, ``tiered`` shares one market-cap lookup across both sleeves.
    """
    if mode == "flat":
        return TransactionCostModel
    if mode == "tiered":
        mcap_lookup = market_caps()
        return lambda: MCapTieredCostModel(MCapTieredCostConfig(), mcap_lookup=mcap_lookup)
    raise ValueError(f"Unknown --cost-model mode: {mode!r}")


def _run_sleeve(
    *,
    builder: UniverseBuilder,
    signal: SignalFn,
    cached_storage: PrefetchedPricesStorage,
    portfolio: PortfolioConstructor,
    cost_factory: CostModelFactory,
    rf: MonthlyRateProvider,
    args: argparse.Namespace,
) -> BacktestResults:
    """One long-only top-decile sleeve under the supplied cost config."""
    deps = EngineDependencies(
        universe_builder=builder,
        portfolio=portfolio,
        cost_model=cost_factory(),
        rate_provider=rf,
        prices_storage=cached_storage,
        signal_fn=signal,
    )
    engine = BacktestEngine(
        config=BacktestConfig(rebalance_frequency="monthly"),
        deps=deps,
    )
    return engine.run(
        start=args.start,
        end=args.end,
        initial_capital=args.initial_capital / 2.0,  # each sleeve starts at half
    )


# ----- 50/50 combiner ----------------------------------------------------


def _combine_sleeves(
    *,
    m_results: BacktestResults,
    lv_results: BacktestResults,
    initial_capital: float,
    sleeve_transfer_bps: float,
) -> CombinedSeries:
    """Walk forward day by day. On each monthly rebalance date,
    snap sleeve capital back to 50/50 and charge a transfer cost on
    the dollars that actually move.

    The reset cost is ``|delta_capital| * sleeve_transfer_bps / 10_000``
    where ``delta_capital = (m_value - lv_value) / 2`` (one sleeve
    sends, the other receives — both legs pay the round-trip spread
    once, which is exactly ``round_trip_bps`` on the moved notional).

    Daily returns are reported AFTER the transfer cost on rebalance
    days — so the combined Sharpe directly reflects the cost of
    maintaining the 50/50 target.
    """
    m_returns = m_results.daily_total_returns
    lv_returns = lv_results.daily_total_returns
    if m_returns.empty or lv_returns.empty:
        return CombinedSeries(
            net_returns=pd.Series(dtype="float64", name="combined_return"),
            equity_curve=pd.Series(dtype="float64", name="combined_value"),
            m_weight=pd.Series(dtype="float64", name="m_weight"),
            lv_weight=pd.Series(dtype="float64", name="lv_weight"),
            sleeve_transfer_cost_total=0.0,
            n_rebalances=0,
        )

    common_index = m_returns.index.intersection(lv_returns.index).sort_values()
    rebalance_dates = {
        pd.Timestamp(d) for d in m_results.turnover_per_rebalance.index
    }

    half = initial_capital / 2.0
    m_value = half
    lv_value = half
    total_yesterday = initial_capital

    out_returns: dict[pd.Timestamp, float] = {}
    out_equity: dict[pd.Timestamp, float] = {}
    out_m_w: dict[pd.Timestamp, float] = {}
    out_lv_w: dict[pd.Timestamp, float] = {}
    transfer_cost_total = 0.0
    n_rebalances = 0
    rate = sleeve_transfer_bps / 10_000.0

    for ts in common_index:
        m_value *= 1.0 + float(m_returns.loc[ts])
        lv_value *= 1.0 + float(lv_returns.loc[ts])

        ts_date = ts.date() if hasattr(ts, "date") else ts
        ts_norm = pd.Timestamp(ts_date)
        if ts_norm in rebalance_dates:
            total_pre = m_value + lv_value
            delta = abs(m_value - lv_value) / 2.0
            transfer_cost = delta * rate
            transfer_cost_total += transfer_cost
            total_after = total_pre - transfer_cost
            half = total_after / 2.0
            m_value = half
            lv_value = half
            n_rebalances += 1

        total_today = m_value + lv_value
        ret = (total_today / total_yesterday) - 1.0 if total_yesterday > 0 else 0.0
        out_returns[ts] = ret
        out_equity[ts] = total_today
        out_m_w[ts] = (m_value / total_today) if total_today > 0 else 0.5
        out_lv_w[ts] = (lv_value / total_today) if total_today > 0 else 0.5
        total_yesterday = total_today

    return CombinedSeries(
        net_returns=pd.Series(out_returns, name="combined_return", dtype="float64"),
        equity_curve=pd.Series(out_equity, name="combined_value", dtype="float64"),
        m_weight=pd.Series(out_m_w, name="m_weight", dtype="float64"),
        lv_weight=pd.Series(out_lv_w, name="lv_weight", dtype="float64"),
        sleeve_transfer_cost_total=transfer_cost_total,
        n_rebalances=n_rebalances,
    )


# ----- trading -----------------------------------------------------------


def before_costs(results: BacktestResults) -> BacktestResults:
    return replace(results, daily_total_returns=results.daily_gross_returns)


def trading_log(sleeves: Mapping[str, BacktestResults]) -> pd.DataFrame:
    """Each rebalance by sleeve: turnover, number of names right after it,
    and the commission as a share of the sleeve's value."""
    columns = {}
    for sleeve, results in sleeves.items():
        turnover = results.turnover_per_rebalance
        turnover = turnover.set_axis(pd.to_datetime(turnover.index))
        # A rebalance day closes one holding period and opens the next.
        opened_that_day = ~results.weights_history.index.duplicated(keep="last")
        names = (results.weights_history[opened_that_day] > 0.0).sum(axis=1)
        columns[f"{sleeve}_turnover"] = turnover
        columns[f"{sleeve}_names"] = names.loc[turnover.index]
        costs = results.costs_per_rebalance
        value_before_trade = results.daily_portfolio_value.loc[costs.index] + costs["total"]
        columns[f"{sleeve}_commission"] = costs["commission"] / value_before_trade
    return pd.DataFrame(columns)


# ----- ETF daily returns -------------------------------------------------


def _etf_daily_returns(
    session: sa.orm.Session,
    storage: PricesStorage,
    ticker: str,
    start: date,
    end: date,
) -> pd.Series:
    """Pull a benchmark ETF's daily adjusted-close pct-change between
    ``start`` and ``end``. Returns an empty series if the ticker is
    not seeded or has no parquet bars."""
    sec = session.scalars(
        sa.select(Security)
        .join(SecurityTicker, Security.security_id == SecurityTicker.security_id)
        .where(SecurityTicker.ticker == ticker)
        .limit(1)
    ).first()
    name = f"{ticker.lower()}_return"
    if sec is None:
        _log.warning("combined.etf.not_in_db", ticker=ticker)
        return pd.Series(dtype="float64", name=name)
    history = storage.read_security(sec.security_id)
    if history.is_empty():
        _log.warning("combined.etf.parquet_empty", ticker=ticker)
        return pd.Series(dtype="float64", name=name)
    df = pd.DataFrame(
        {
            "date": history["date"].to_list(),
            "adjusted_close": history["adjusted_close"].to_list(),
        }
    )
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")
    df = df.loc[pd.Timestamp(start) : pd.Timestamp(end)]
    return df["adjusted_close"].pct_change().fillna(0.0).rename(name)


# ----- metrics -----------------------------------------------------------


def _annualised_return(daily: pd.Series) -> float:
    if daily.empty:
        return 0.0
    compound = float((1.0 + daily).prod())
    if compound <= 0.0:
        return 0.0
    years = len(daily) / _TRADING_DAYS_PER_YEAR
    if years <= 0.0:
        return 0.0
    return float(compound ** (1.0 / years) - 1.0)


def _annualised_vol(daily: pd.Series) -> float:
    if len(daily) < _MIN_OBS_FOR_STD:
        return 0.0
    return float(float(daily.std(ddof=1)) * (_TRADING_DAYS_PER_YEAR**0.5))


def _sharpe(daily: pd.Series, rf: MonthlyRateProvider) -> float:
    if len(daily) < _MIN_OBS_FOR_STD:
        return 0.0
    window = pd.DatetimeIndex(daily.index)
    excess = daily_excess_returns(daily, rf.get_rates(window[0].date(), window[-1].date()))
    std = float(excess.std(ddof=1))
    if std == 0.0:
        return 0.0
    return float(float(excess.mean()) / std * (_TRADING_DAYS_PER_YEAR**0.5))


def _max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    peak = equity.cummax()
    drawdown = (equity - peak) / peak
    return float(drawdown.min())


_CI_95_Z = 1.96


@dataclass(frozen=True, slots=True)
class CapmResult:
    """Beta + alpha + significance for a monthly CAPM regression."""

    beta: float
    alpha_monthly: float
    alpha_se_monthly: float
    alpha_t_stat: float
    alpha_ci_low_monthly: float
    alpha_ci_high_monthly: float


def _capm_beta_alpha(
    strategy_daily: pd.Series,
    market_daily: pd.Series,
    *,
    rf: MonthlyRateProvider,
) -> CapmResult:
    """Monthly CAPM regression. Returns beta, alpha and 95% CI."""
    nan = CapmResult(
        beta=float("nan"),
        alpha_monthly=float("nan"),
        alpha_se_monthly=float("nan"),
        alpha_t_stat=float("nan"),
        alpha_ci_low_monthly=float("nan"),
        alpha_ci_high_monthly=float("nan"),
    )
    if strategy_daily.empty or market_daily.empty:
        return nan
    s_m = (1.0 + strategy_daily).resample("ME").prod() - 1.0
    m_m = (1.0 + market_daily).resample("ME").prod() - 1.0
    aligned = pd.concat(
        [s_m.rename("s"), m_m.rename("m")], axis=1, join="inner"
    )
    if len(aligned) < _MIN_OBS_FOR_STD:
        return nan
    rf_monthly = rf.monthly_on(pd.DatetimeIndex(aligned.index))
    s_excess = aligned["s"] - rf_monthly
    m_excess = aligned["m"] - rf_monthly
    var_m = float(m_excess.var(ddof=1))
    if var_m == 0.0:
        return nan
    beta = float(s_excess.cov(m_excess) / var_m)
    alpha = float(s_excess.mean() - beta * m_excess.mean())
    residual = s_excess - (alpha + beta * m_excess)
    n = int(residual.notna().sum())
    std = float(residual.std(ddof=1))
    if n < _MIN_OBS_FOR_STD or std == 0.0 or not pd.notna(std):
        return CapmResult(
            beta=beta,
            alpha_monthly=alpha,
            alpha_se_monthly=float("nan"),
            alpha_t_stat=float("nan"),
            alpha_ci_low_monthly=float("nan"),
            alpha_ci_high_monthly=float("nan"),
        )
    se = std / (n**0.5)
    t_stat = alpha / se if se > 0 else float("nan")
    return CapmResult(
        beta=beta,
        alpha_monthly=alpha,
        alpha_se_monthly=se,
        alpha_t_stat=t_stat,
        alpha_ci_low_monthly=alpha - _CI_95_Z * se,
        alpha_ci_high_monthly=alpha + _CI_95_Z * se,
    )


def _monthly_corr(a: pd.Series, b: pd.Series) -> float:
    """Pearson correlation of two daily-return series after monthly
    compounding. Returns NaN if either series is empty or alignment
    leaves fewer than two observations."""
    if a.empty or b.empty:
        return float("nan")
    a_m = (1.0 + a).resample("ME").prod() - 1.0
    b_m = (1.0 + b).resample("ME").prod() - 1.0
    aligned = pd.concat(
        [a_m.rename("a"), b_m.rename("b")], axis=1, join="inner"
    )
    if len(aligned) < _MIN_OBS_FOR_STD:
        return float("nan")
    return float(aligned["a"].corr(aligned["b"]))


# ----- plots -------------------------------------------------------------


def _write_plots(
    *,
    combined: CombinedSeries,
    m_results: BacktestResults,
    lv_results: BacktestResults,
    spy_returns: pd.Series,
    mtum_returns: pd.Series,
    usmv_returns: pd.Series,
    output_dir: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(10, 4.5))
    if not combined.equity_curve.empty:
        c = combined.equity_curve / combined.equity_curve.iloc[0]
        ax.plot(c.index, c.values, label="Combined 50/50 (net)", linewidth=1.8)
    if not m_results.daily_portfolio_value.empty:
        m = (
            m_results.daily_portfolio_value
            / m_results.daily_portfolio_value.iloc[0]
        )
        ax.plot(m.index, m.values, label="Momentum sleeve (net)", linewidth=1.2, alpha=0.85)
    if not lv_results.daily_portfolio_value.empty:
        lv = (
            lv_results.daily_portfolio_value
            / lv_results.daily_portfolio_value.iloc[0]
        )
        ax.plot(lv.index, lv.values, label="Low-vol sleeve (net)", linewidth=1.2, alpha=0.85)
    for series, label, alpha in (
        (spy_returns, "SPY", 0.7),
        (mtum_returns, "MTUM", 0.7),
        (usmv_returns, "USMV", 0.7),
    ):
        if not series.empty:
            curve = (1.0 + series).cumprod()
            ax.plot(curve.index, curve.values, label=label, linewidth=1.0, alpha=alpha)
    ax.set_title("Combined 50/50 vs sleeves vs factor ETFs (rebased to 1.0)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative return")
    ax.grid(visible=True, alpha=0.3)
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(output_dir / "equity_combined.png", dpi=100)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 3))
    if not combined.equity_curve.empty:
        peak = combined.equity_curve.cummax()
        dd = (combined.equity_curve - peak) / peak
        ax.fill_between(dd.index, dd.values, 0, color="red", alpha=0.4)
    ax.set_title("Combined 50/50 drawdown (net of all costs)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Drawdown")
    ax.grid(visible=True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_dir / "drawdown_combined.png", dpi=100)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 3))
    if not combined.m_weight.empty:
        ax.plot(
            combined.m_weight.index,
            combined.m_weight.values,
            label="Momentum sleeve weight",
            linewidth=1.0,
        )
        ax.plot(
            combined.lv_weight.index,
            combined.lv_weight.values,
            label="Low-vol sleeve weight",
            linewidth=1.0,
        )
    ax.axhline(0.5, color="grey", linestyle="--", linewidth=0.7, alpha=0.6)
    ax.set_title("Sleeve weights between monthly resets")
    ax.set_xlabel("Date")
    ax.set_ylabel("Weight")
    ax.set_ylim(0.3, 0.7)
    ax.grid(visible=True, alpha=0.3)
    ax.legend(loc="best", fontsize=9)
    fig.tight_layout()
    fig.savefig(output_dir / "sleeve_weights.png", dpi=100)
    plt.close(fig)


# ----- report ------------------------------------------------------------

_WEIGHTING_TEXT = {
    "equal": "equal",
    "cap": "market cap, an issuer's cap split between its share classes",
}


def _holding_text(hold_deciles: int) -> str:
    if hold_deciles == 1:
        return ""
    return (
        "\n**Holding:** bought in the top 10% of the signal, "
        f"sold below the top {hold_deciles}0%."
    )


_COST_TEXT = {
    "flat": "10 bps round-trip on every name",
    "tiered": "6 to 30 bps round-trip by market cap (`MCapTieredCostConfig`)",
}


def _render_report(
    *,
    combined: CombinedSeries,
    m_results: BacktestResults,
    lv_results: BacktestResults,
    spy_returns: pd.Series,
    mtum_returns: pd.Series,
    usmv_returns: pd.Series,
    rf: MonthlyRateProvider,
    args: argparse.Namespace,
    universe_config: UniverseConfig,
) -> str:
    # Per-sleeve summaries from each engine result (after its own
    # internal rebalance costs).
    m_summary = _sleeve_summary("Momentum 12-1 LO", m_results)
    lv_summary = _sleeve_summary("Low Vol 252 LO", lv_results)
    c_summary = SleeveSummary(
        name="Combined 50/50",
        total_return=(
            float(combined.equity_curve.iloc[-1] / combined.equity_curve.iloc[0] - 1.0)
            if not combined.equity_curve.empty
            else 0.0
        ),
        annualized_return=_annualised_return(combined.net_returns),
        annualized_volatility=_annualised_vol(combined.net_returns),
        sharpe_ratio=_sharpe(combined.net_returns, rf),
        max_drawdown=_max_drawdown(combined.equity_curve),
    )

    spy_summary = _series_summary("SPY", spy_returns, rf)
    mtum_summary = _series_summary("MTUM", mtum_returns, rf)
    usmv_summary = _series_summary("USMV", usmv_returns, rf)

    side_by_side = _format_side_by_side(
        [c_summary, m_summary, lv_summary, spy_summary, mtum_summary, usmv_summary]
    )

    # Correlation matrix (monthly).
    corr_matrix = _format_corr_matrix(
        combined=combined.net_returns,
        m_returns=m_results.daily_total_returns,
        lv_returns=lv_results.daily_total_returns,
        spy=spy_returns,
        mtum=mtum_returns,
        usmv=usmv_returns,
    )

    # CAPM regressions vs SPY for combined + sleeves.
    c_capm = _capm_beta_alpha(combined.net_returns, spy_returns, rf=rf)
    m_capm = _capm_beta_alpha(m_results.daily_total_returns, spy_returns, rf=rf)
    lv_capm = _capm_beta_alpha(lv_results.daily_total_returns, spy_returns, rf=rf)

    # Sleeve-level monthly correlation — the diversification measure.
    sleeve_corr = _monthly_corr(
        m_results.daily_total_returns, lv_results.daily_total_returns
    )

    # Decision: does the momentum sleeve improve risk-adjusted return?
    delta_sharpe = c_summary.sharpe_ratio - lv_summary.sharpe_ratio
    if delta_sharpe > 0.02:  # noqa: PLR2004 — local threshold for "meaningful"
        verdict = (
            "**Adding the momentum sleeve helps.** Combined Sharpe of "
            f"**{c_summary.sharpe_ratio:.2f}** is above the low-vol-only "
            f"baseline of **{lv_summary.sharpe_ratio:.2f}** by "
            f"**+{delta_sharpe:.2f}**."
        )
    elif delta_sharpe < -0.02:  # noqa: PLR2004
        verdict = (
            "**Adding the momentum sleeve hurts.** Combined Sharpe of "
            f"**{c_summary.sharpe_ratio:.2f}** is below the low-vol-only "
            f"baseline of **{lv_summary.sharpe_ratio:.2f}** by "
            f"**{delta_sharpe:.2f}**. The momentum sleeve drags the book."
        )
    else:
        verdict = (
            "**Adding the momentum sleeve is roughly neutral.** Combined "
            f"Sharpe **{c_summary.sharpe_ratio:.2f}** vs low-vol-only "
            f"**{lv_summary.sharpe_ratio:.2f}** (Δ {delta_sharpe:+.2f}); "
            "the diversification benefit is real but the cost drag of "
            "the momentum sleeve offsets it."
        )

    return f"""# Combined 50/50 momentum + low-vol portfolio

**Window:** {args.start} -> {args.end}
**Initial capital:** {args.initial_capital:,.0f} (split 50/50 between sleeves)
**Universe rule:** top-{universe_config.max_universe_size} by market cap,
{universe_config.buffer_band_pct:.0%} buffer band; price >= ${universe_config.min_price:.0f},
ADV60 >= ${universe_config.min_adv_60d:,.0f}, mcap >= ${universe_config.min_market_cap:,.0f}.
**Rebalance:** monthly (both sleeves) + capital reset to 50/50 on the same dates.
**Weights inside each sleeve:** {_WEIGHTING_TEXT[args.weighting]}.{_holding_text(args.hold_deciles)}
**Sleeve costs:** {_COST_TEXT[args.cost_model]}.
**Sleeve-to-sleeve transfer:** **{args.sleeve_transfer_bps:.1f} bps** on each
50/50 reset, applied to the dollars that actually move.

## Headline decision

{verdict}

* Sleeve-to-sleeve correlation (monthly): **{sleeve_corr:+.3f}**.
  Lower correlation drives the diversification benefit; if this is
  close to 1.0 the two sleeves are running similar bets.
* Combined annualised return: **{c_summary.annualized_return:+.2%}**
  (vs low-vol-only **{lv_summary.annualized_return:+.2%}**, momentum-only
  **{m_summary.annualized_return:+.2%}**).
* Combined max drawdown: **{c_summary.max_drawdown:.2%}**
  (vs low-vol-only **{lv_summary.max_drawdown:.2%}**).
* Total sleeve-to-sleeve transfer cost over the window:
  **${combined.sleeve_transfer_cost_total:,.0f}** over
  **{combined.n_rebalances}** rebalances.

## Side-by-side (net of all costs)

{side_by_side}

## Monthly correlation matrix

{corr_matrix}

## CAPM regressions vs SPY (monthly)

{_format_capm_table(c_capm, m_capm, lv_capm)}

**Significance read:** an alpha t-stat with absolute value above 2
clears the conventional bar for "alpha is distinguishable from zero
on this sample". A 95% CI that includes zero means the realised
alpha is statistically indistinguishable from noise.

## Cumulative return chart

![Equity combined](equity_combined.png)

## Drawdown

![Drawdown combined](drawdown_combined.png)

## Sleeve weights (drift between resets)

![Sleeve weights](sleeve_weights.png)

## Interpretation

For a retail allocator deciding between **MTUM + USMV at fixed
ratios** vs **building the two sleeves in-house from the top-1000
universe**, the relevant comparisons are in the side-by-side above.
The retail-ETF benchmarks (MTUM, USMV) deliver factor-tilted
exposure with low management fees but include some of the
construction inefficiencies of broad-cap underlying indices; the
in-house sleeves trade a tighter top-decile universe but pay
explicit transaction costs (and would pay tax drag and tracking
costs that the ETF wrapper absorbs).

The book-level monthly correlation between the two sleeves
(**{sleeve_corr:+.3f}**) is the load-bearing diversification number.
Low correlation means the combined book's volatility falls below
the simple average of the two sleeves' vols (true diversification);
high correlation means the two are essentially running the same
bet and combining them produces little risk-adjusted improvement.

## Files

* `momentum_lowvol_combined.md` — this report
* `equity_combined.png` — combined + sleeve + ETF cumulative-return chart
* `drawdown_combined.png` — combined net drawdown
* `sleeve_weights.png` — drift of sleeve weights between monthly resets

## What is intentionally not in this report

* No walk-forward; this is a single-window backtest.
* No allocation-size optimisation. The 50/50 split is the deliberate
  "to start" choice the user named; risk-parity or signal-strength-
  weighted blends are out of scope.
"""


def _sleeve_summary(name: str, results: BacktestResults) -> SleeveSummary:
    return SleeveSummary(
        name=name,
        total_return=results.total_return,
        annualized_return=results.annualized_return,
        annualized_volatility=results.annualized_volatility,
        sharpe_ratio=results.sharpe_ratio,
        max_drawdown=results.max_drawdown,
    )


def _series_summary(name: str, returns: pd.Series, rf: MonthlyRateProvider) -> SleeveSummary:
    """Build a SleeveSummary from a daily-return series alone (used
    for SPY/MTUM/USMV which have no BacktestResults wrapper)."""
    if returns.empty:
        return SleeveSummary(
            name=name,
            total_return=0.0,
            annualized_return=0.0,
            annualized_volatility=0.0,
            sharpe_ratio=0.0,
            max_drawdown=0.0,
        )
    equity = (1.0 + returns).cumprod()
    return SleeveSummary(
        name=name,
        total_return=float(equity.iloc[-1] - 1.0),
        annualized_return=_annualised_return(returns),
        annualized_volatility=_annualised_vol(returns),
        sharpe_ratio=_sharpe(returns, rf),
        max_drawdown=_max_drawdown(equity),
    )


def _format_capm_table(
    combined: CapmResult,
    momentum: CapmResult,
    low_vol: CapmResult,
) -> str:
    rows = (
        ("Combined 50/50", combined),
        ("Momentum sleeve (LO)", momentum),
        ("Low-vol sleeve (LO)", low_vol),
    )
    header = (
        "| Strategy | Beta | Monthly alpha | Annualised alpha | "
        "Alpha t-stat | Annualised CI (95%) |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: |\n"
    )
    lines: list[str] = []
    for name, r in rows:
        ann_alpha = r.alpha_monthly * 12.0
        ann_ci_low = r.alpha_ci_low_monthly * 12.0
        ann_ci_high = r.alpha_ci_high_monthly * 12.0
        lines.append(
            f"| {name} | {r.beta:+.3f} | {r.alpha_monthly:+.4f} | "
            f"{ann_alpha:+.2%} | {r.alpha_t_stat:+.2f} | "
            f"[{ann_ci_low:+.2%}, {ann_ci_high:+.2%}] |"
        )
    return header + "\n".join(lines)


def _format_side_by_side(rows: list[SleeveSummary]) -> str:
    header = (
        "| Strategy | Total return | Annualised | Vol | Sharpe | Max DD |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: |\n"
    )
    body = "\n".join(
        f"| {r.name} | {r.total_return:+.2%} | {r.annualized_return:+.2%} | "
        f"{r.annualized_volatility:.2%} | {r.sharpe_ratio:.2f} | "
        f"{r.max_drawdown:.2%} |"
        for r in rows
    )
    return header + body


def _format_corr_matrix(
    *,
    combined: pd.Series,
    m_returns: pd.Series,
    lv_returns: pd.Series,
    spy: pd.Series,
    mtum: pd.Series,
    usmv: pd.Series,
) -> str:
    series_by_name = {
        "Combined": combined,
        "Momentum": m_returns,
        "Low-vol": lv_returns,
        "SPY": spy,
        "MTUM": mtum,
        "USMV": usmv,
    }
    monthly: dict[str, pd.Series] = {}
    for name, s in series_by_name.items():
        if s.empty:
            monthly[name] = pd.Series(dtype="float64")
        else:
            monthly[name] = (1.0 + s).resample("ME").prod() - 1.0

    names = list(series_by_name.keys())
    header = "| | " + " | ".join(names) + " |\n"
    sep = "| --- | " + " | ".join(["---:"] * len(names)) + " |\n"
    lines: list[str] = []
    for row_name in names:
        cells: list[str] = []
        for col_name in names:
            a = monthly[row_name]
            b = monthly[col_name]
            if a.empty or b.empty:
                cells.append("-")
                continue
            aligned = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner")
            if len(aligned) < _MIN_OBS_FOR_STD:
                cells.append("-")
                continue
            cells.append(f"{float(aligned['a'].corr(aligned['b'])):+.2f}")
        lines.append(f"| **{row_name}** | " + " | ".join(cells) + " |")
    return header + sep + "\n".join(lines)


# ----- CLI ---------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the combined 50/50 momentum + low-vol portfolio backtest "
            "and write the decision-point report."
        ),
    )
    parser.add_argument("--start", type=date.fromisoformat, default=date(2014, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2024, 12, 31))
    parser.add_argument("--initial-capital", type=float, default=100_000.0)
    parser.add_argument(
        "--sleeve-transfer-bps",
        type=float,
        default=10.0,
        help=(
            "Round-trip cost (bps) on dollars moved between sleeves at the "
            "monthly 50/50 reset. Matches the default in-engine cost config."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Output directory (default: results/momentum_lowvol_combined "
            "for flat costs, results/momentum_lowvol_combined_tiered for "
            "tiered costs)."
        ),
    )
    parser.add_argument(
        "--cost-model",
        choices=("flat", "tiered"),
        default="flat",
    )
    parser.add_argument(
        "--weighting",
        choices=tuple(_WEIGHTING_TEXT),
        default="equal",
        help="Weights inside each sleeve: equal, or by market cap.",
    )
    parser.add_argument(
        "--hold-deciles",
        type=int,
        default=1,
        help="Sell a name when it leaves this many top deciles of the signal (default: 1).",
    )
    parser.add_argument(
        "--max-universe-size",
        type=int,
        default=1000,
    )
    parser.add_argument(
        "--min-market-cap",
        type=float,
        default=1_000_000_000.0,
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
