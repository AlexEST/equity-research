"""Can a market-timing rule get past SPY, or match its Sharpe with a
smaller drawdown?

Protocol, fixed on 2026-12-22 before any result was seen:

* Three rules, all driven by SPY's own past returns, decided at each
  month-end and filled at the next session's close. The numbers come
  from the literature, not from a search: ten month-ends for the trend
  (Faber 2007), the previous 21 sessions for volatility (Moreira &
  Muir 2017), and a 12% target, one of the S&P 500 Daily Risk Control
  index levels. Exposure never exceeds 1.0.
* **Choice** on SPY alone, 1994-2013: the rule with the highest Sharpe
  is the chosen one.
* **Check** on 2014-2024, which the choice never saw: SPY, the MTUM +
  USMV pair, and the project's own long-only strategies.
* **Holdout** from 2025 on, for the ETFs (the strategies stop in 2024).

Two ways to succeed, matching the project goal: a higher annual return
than SPY, or a Sharpe at least as high with a smaller drawdown. Holding
part of SPY in T-bills keeps the Sharpe and shrinks the drawdown for
free, so the second way also requires a smaller drawdown than the
SPY + T-bill mix of the same volatility.

The stock strategies are measured on companies that still trade today
(delisted ones have no prices loaded), which flatters them. The ETF
rows do not have that problem.

Prerequisite: ``validate_combined.py --cost-model tiered``, which
writes the strategies' daily returns. Output:
``results/market_timing/market_timing.md``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path

import pandas as pd

from equity_research.backtester.costs import MCapTieredCostConfig, TransactionCostConfig
from equity_research.backtester.rates import MonthlyRateProvider, daily_rates
from equity_research.backtester.results import BacktestResults
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging
from equity_research.portfolio.market_timing import (
    fill_next_session,
    time_portfolio,
    trend_exposure,
    vol_target_exposure,
)
from equity_research.validation.sharpe_difference import (
    SharpeDifference,
    bootstrap_sharpe_difference,
)
from scripts.validate_combined import DAILY_RETURNS_FILE, _etf_daily_returns

_SPY_FIRST_DAY = date(1993, 1, 29)
_CHOICE_START, _CHOICE_END = pd.Timestamp("1994-01-01"), pd.Timestamp("2013-12-31")
_CHECK_START, _CHECK_END = pd.Timestamp("2014-01-01"), pd.Timestamp("2024-12-31")
_HOLDOUT_START = pd.Timestamp("2025-01-01")

_TREND_MONTHS = 10
_VOL_TARGET = 0.12
_VOL_LOOKBACK_DAYS = 21
# Eleven is the longest average that SPY's history allows by January 1994.
_SENSITIVITY_TREND_MONTHS = (6, 8, 10, 11)
_SENSITIVITY_VOL_TARGETS = (0.08, 0.10, 0.12, 0.15)

_BUY_AND_HOLD = "Always invested"
_BOOTSTRAP_SEED = 20261222
_FLOAT_NOISE = 1e-9

_ETF_ROUND_TRIP_BPS = TransactionCostConfig().cost_bps_round_trip
# The dearest tier: timing trades the whole basket, small names included.
_BASKET_ROUND_TRIP_BPS = MCapTieredCostConfig().fallback_bps_round_trip

ExposureRule = Callable[[pd.Series, list[date]], pd.Series]


def _trend(months: int) -> ExposureRule:
    return lambda returns, month_ends: trend_exposure(returns, month_ends, months=months)


def _vol_target(target: float) -> ExposureRule:
    return lambda returns, month_ends: vol_target_exposure(
        returns, month_ends, annual_vol_target=target, lookback_days=_VOL_LOOKBACK_DAYS
    )


def _trend_and_vol(returns: pd.Series, month_ends: list[date]) -> pd.Series:
    trend = _trend(_TREND_MONTHS)(returns, month_ends)
    return (trend * _vol_target(_VOL_TARGET)(returns, month_ends)).dropna()


_RULES: dict[str, ExposureRule] = {
    "Trend, 10 months": _trend(_TREND_MONTHS),
    "Volatility target 12%": _vol_target(_VOL_TARGET),
    "Trend and volatility target": _trend_and_vol,
}


class Verdict(Enum):
    BEATS_RETURN = "higher return than SPY"
    BEATS_RISK_ADJUSTED = "Sharpe of SPY or better, smaller drawdown"
    MISSES = "no"


@dataclass(frozen=True, slots=True)
class Portfolio:
    """A return stream that a timing rule can be applied to."""

    name: str
    returns: pd.Series
    round_trip_bps: float


@dataclass(frozen=True, slots=True)
class Market:
    """What every evaluation needs: SPY since 1993 and the T-bill rate."""

    spy: pd.Series
    cash: pd.Series

    @property
    def sessions(self) -> pd.DatetimeIndex:
        return pd.DatetimeIndex(self.spy.index)

    @property
    def month_ends(self) -> list[date]:
        by_month = self.spy.groupby(self.sessions.to_period("M"))
        return [day.date() for day in by_month.tail(1).index]

    def measure(self, returns: pd.Series) -> BacktestResults:
        return BacktestResults(
            daily_total_returns=returns,
            daily_excess_returns=returns - self.cash.loc[returns.index],
            daily_portfolio_value=(1.0 + returns).cumprod(),
        )


@dataclass(frozen=True, slots=True)
class Evaluation:
    portfolio: str
    rule: str
    results: BacktestResults
    average_exposure: float
    same_vol_spy_mix: BacktestResults
    sharpe_vs_spy: SharpeDifference
    verdict: Verdict


def spy_mix_at_same_volatility(
    strategy: BacktestResults, spy: BacktestResults, cash: pd.Series
) -> BacktestResults:
    """SPY and T-bills in the proportion that has the strategy's risk."""
    spy_share = strategy.daily_excess_returns.std(ddof=1) / spy.daily_excess_returns.std(ddof=1)
    excess = spy_share * spy.daily_excess_returns
    returns = excess + cash.loc[excess.index]
    return BacktestResults(
        daily_total_returns=returns,
        daily_excess_returns=excess,
        daily_portfolio_value=(1.0 + returns).cumprod(),
        periods_per_year=spy.periods_per_year,
    )


def judge(strategy: BacktestResults, spy: BacktestResults, cash: pd.Series) -> Verdict:
    if strategy.annualized_return > spy.annualized_return + _FLOAT_NOISE:
        return Verdict.BEATS_RETURN
    if keeps_sharpe_with_smaller_drawdown(strategy, spy, cash):
        return Verdict.BEATS_RISK_ADJUSTED
    return Verdict.MISSES


def keeps_sharpe_with_smaller_drawdown(
    strategy: BacktestResults, spy: BacktestResults, cash: pd.Series
) -> bool:
    """The drawdown must also beat the SPY + T-bill mix, which shrinks it for free."""
    mix = spy_mix_at_same_volatility(strategy, spy, cash)
    smallest_free_drawdown = max(spy.max_drawdown, mix.max_drawdown)
    return (
        strategy.sharpe_ratio >= spy.sharpe_ratio - _FLOAT_NOISE
        and strategy.max_drawdown > smallest_free_drawdown + _FLOAT_NOISE
    )


def _evaluate(portfolio: Portfolio, rule_name: str, market: Market) -> Evaluation:
    if rule_name == _BUY_AND_HOLD:
        returns, average_exposure = portfolio.returns, 1.0
    else:
        decisions = _RULES[rule_name](market.spy, market.month_ends)
        returns, average_exposure = _apply(portfolio, decisions, market)
    results = market.measure(returns)
    spy = market.measure(market.spy.loc[returns.index])
    return Evaluation(
        portfolio=portfolio.name,
        rule=rule_name,
        results=results,
        average_exposure=average_exposure,
        same_vol_spy_mix=spy_mix_at_same_volatility(results, spy, market.cash),
        sharpe_vs_spy=bootstrap_sharpe_difference(
            results.daily_excess_returns, spy.daily_excess_returns, seed=_BOOTSTRAP_SEED
        ),
        verdict=judge(results, spy, market.cash),
    )


def _apply(portfolio: Portfolio, decisions: pd.Series, market: Market) -> tuple[pd.Series, float]:
    timed = time_portfolio(
        portfolio.returns,
        fill_next_session(decisions, market.sessions),
        market.cash,
        round_trip_bps=portfolio.round_trip_bps,
    )
    return timed.returns, float(timed.exposure.mean())


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    storage = PricesStorage(settings.parquet_dir)
    with session_scope() as session:
        spy, mtum, usmv = (
            _etf_daily_returns(session, storage, ticker, _SPY_FIRST_DAY, args.end)
            for ticker in ("SPY", "MTUM", "USMV")
        )
    rf = MonthlyRateProvider(
        FrenchDataFetcher(cache_dir=settings.french_cache_dir).fetch_rf_monthly()
    )
    market = Market(
        spy=spy, cash=daily_rates(rf.get_rates(_SPY_FIRST_DAY, args.end), spy.index)
    )
    # Rebalanced daily; both legs are index funds, so the split barely drifts.
    etf_pair = ((mtum + usmv) / 2.0).dropna()
    strategies = _load_strategy_returns(args.strategy_returns)

    spy_for_choice = Portfolio(
        "SPY", spy.truncate(_CHOICE_START, _CHOICE_END), _ETF_ROUND_TRIP_BPS
    )
    choice = [_evaluate(spy_for_choice, rule, market) for rule in (_BUY_AND_HOLD, *_RULES)]
    chosen = max(choice[1:], key=lambda e: e.results.sharpe_ratio).rule

    check_days = strategies.truncate(_CHECK_START, _CHECK_END).index
    check_portfolios = [
        Portfolio("SPY", spy.loc[check_days], _ETF_ROUND_TRIP_BPS),
        Portfolio("MTUM + USMV", etf_pair.loc[check_days], _ETF_ROUND_TRIP_BPS),
        *(
            Portfolio(f"Stocks: {name}", strategies.loc[check_days, name], _BASKET_ROUND_TRIP_BPS)
            for name in strategies.columns
        ),
    ]
    check = [
        _evaluate(portfolio, rule, market)
        for portfolio in check_portfolios
        for rule in (_BUY_AND_HOLD, *_RULES)
    ]
    holdout_portfolios = [
        Portfolio(name, returns.truncate(_HOLDOUT_START), _ETF_ROUND_TRIP_BPS)
        for name, returns in (("SPY", spy), ("MTUM + USMV", etf_pair))
    ]
    holdout = [
        _evaluate(portfolio, rule, market)
        for portfolio in holdout_portfolios
        for rule in (_BUY_AND_HOLD, *_RULES)
    ]

    whole_history = [
        _evaluate(
            Portfolio("SPY", spy.truncate(_CHOICE_START), _ETF_ROUND_TRIP_BPS), rule, market
        )
        for rule in (_BUY_AND_HOLD, *_RULES)
    ]

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "market_timing.md"
    report_path.write_text(
        _render_report(
            chosen,
            Sections(choice=choice, check=check, holdout=holdout, whole_history=whole_history),
            _sensitivity_rows(market),
        ),
        encoding="utf-8",
    )
    print(f"Market-timing report written to {report_path}")
    return 0


def _load_strategy_returns(path: Path) -> pd.DataFrame:
    returns = pd.read_csv(path, index_col="date", parse_dates=True).astype("float64")
    if returns.isna().to_numpy().any():
        raise ValueError(f"{path} has days without a return")
    return returns


def _sensitivity_rows(market: Market) -> list[str]:
    variants = {
        **{f"Trend, {months} months": _trend(months) for months in _SENSITIVITY_TREND_MONTHS},
        **{
            f"Volatility target {target:.0%}": _vol_target(target)
            for target in _SENSITIVITY_VOL_TARGETS
        },
    }
    rows = []
    for name, rule in variants.items():
        cells = []
        for start, end in ((_CHOICE_START, _CHOICE_END), (_CHECK_START, _CHECK_END)):
            portfolio = Portfolio("SPY", market.spy.truncate(start, end), _ETF_ROUND_TRIP_BPS)
            returns, _ = _apply(portfolio, rule(market.spy, market.month_ends), market)
            results = market.measure(returns)
            cells += [f"{results.sharpe_ratio:.2f}", f"{results.max_drawdown:.1%}"]
        rows.append(f"| {name} | {' | '.join(cells)} |")
    return rows


# ----- report ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Sections:
    """The evaluations of each period of the protocol."""

    choice: list[Evaluation]
    check: list[Evaluation]
    holdout: list[Evaluation]
    whole_history: list[Evaluation]


def _render_report(chosen: str, sections: Sections, sensitivity_rows: list[str]) -> str:
    return "\n".join(
        [
            "# Market timing against SPY",
            "",
            "The protocol was fixed before the first run; see the docstring of",
            "`scripts/validate_timing.py`. Exposure is decided from SPY at each month-end,",
            "filled at the next close, and the rest is held in 1-month T-bills.",
            "",
            f"**Rule chosen on SPY 1994-2013: {chosen}.** Goal met with it on 2014-2024: "
            f"{_goal_count(chosen, sections.check)} portfolios; from 2025 on: "
            f"{_goal_count(chosen, sections.holdout)}.",
            "",
            "- *Mix DD* is the drawdown of SPY + T-bills at the same volatility: what anyone",
            "  gets by simply holding less SPY.",
            "- *Sharpe vs SPY* is the difference with its 95% interval (paired block bootstrap).",
            "  An interval that contains zero means the difference may be noise.",
            "- *Goal* is met by a higher annual return than SPY, or by a Sharpe at least as high",
            "  with a drawdown smaller than both SPY's and the mix's.",
            "",
            *_section("Choice: SPY, 1994-2013", sections.choice, chosen),
            *_section("Check: 2014-2024, not used for the choice", sections.check, chosen),
            "The *Stocks* rows only contain companies that still trade today, which flatters",
            "them. The ETF rows do not have that problem.",
            "",
            *_section("Holdout: 2025 on, ETFs only", sections.holdout, chosen),
            *_section("Whole history: SPY", sections.whole_history, chosen),
            "Added after the first run to show the size of the effect over several market",
            "cycles. It contains the choice sample, so it is not a test.",
            "",
            "## Sensitivity of the rules on SPY",
            "",
            "Computed after the choice and never used for it.",
            "",
            "| Rule | Sharpe 1994-2013 | Max DD | Sharpe 2014-2024 | Max DD |",
            "|---|---|---|---|---|",
            *sensitivity_rows,
            "",
        ]
    )


def _goal_count(chosen: str, evaluations: list[Evaluation]) -> str:
    with_chosen_rule = [e for e in evaluations if e.rule == chosen]
    met = sum(e.verdict is not Verdict.MISSES for e in with_chosen_rule)
    return f"{met} of {len(with_chosen_rule)}"


def _section(title: str, evaluations: list[Evaluation], chosen: str) -> list[str]:
    days = evaluations[0].results.daily_total_returns.index
    return [
        f"## {title}",
        "",
        f"{days[0].date()} to {days[-1].date()}. The chosen rule is in bold.",
        "",
        "| Portfolio | Rule | Invested | Return p.a. | Vol | Sharpe | Max DD | Mix DD "
        "| Sharpe vs SPY | Goal |",
        "|---|---|---|---|---|---|---|---|---|---|",
        *(_row(evaluation, chosen) for evaluation in evaluations),
        "",
    ]


def _row(evaluation: Evaluation, chosen: str) -> str:
    results, versus = evaluation.results, evaluation.sharpe_vs_spy
    rule = f"**{evaluation.rule}**" if evaluation.rule == chosen else evaluation.rule
    is_spy_itself = evaluation.portfolio == "SPY" and evaluation.rule == _BUY_AND_HOLD
    versus_cell = (
        "-"
        if is_spy_itself
        else f"{versus.difference:+.2f} [{versus.ci_low:+.2f}, {versus.ci_high:+.2f}]"
    )
    cells = [
        evaluation.portfolio,
        rule,
        f"{evaluation.average_exposure:.0%}",
        f"{results.annualized_return:.2%}",
        f"{results.annualized_volatility:.1%}",
        f"{results.sharpe_ratio:.2f}",
        f"{results.max_drawdown:.1%}",
        f"{evaluation.same_vol_spy_mix.max_drawdown:.1%}",
        versus_cell,
        "-" if is_spy_itself else evaluation.verdict.value,
    ]
    return f"| {' | '.join(cells)} |"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate market-timing rules against SPY.")
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 5, 8))
    parser.add_argument(
        "--strategy-returns",
        type=Path,
        default=Path("results/momentum_lowvol_combined_tiered") / DAILY_RETURNS_FILE,
    )
    parser.add_argument("--output-dir", type=Path, default=Path("results/market_timing"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
