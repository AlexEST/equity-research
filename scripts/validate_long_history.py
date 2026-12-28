"""Do momentum and low volatility beat the market once the companies
that disappeared are counted?

The project's own backtests hold only companies that still trade today:
the prices of delisted ones were never loaded, and the vendor
subscription has ended. The Ken French library publishes the same two
ideas as ready-made portfolios built on CRSP, delisted companies
included, back to 1963. They are not our strategies stock for stock
(value-weighted, all US stocks, 60-day rather than 252-day volatility),
but they answer whether the idea itself reaches the goal.

Protocol, fixed on 2026-12-22 before any result was seen:

* Three portfolios, no variants: the top momentum decile, the lowest-
  volatility decile, and half of each, reset monthly.
* Each pays the yearly cost our own sleeve paid under tiered costs in
  2014-2024. The benchmark, the value-weighted US market, pays nothing.
  The first run used 1.95% and 0.85%, inflated by a market-cap bug that
  charged almost every stock the small-cap rate; both were measured
  again after the fix.
* The goal is judged as in ``validate_timing.py``: a higher annual
  return than the market, or a Sharpe at least as high with a drawdown
  smaller than both the market's and that of the market + T-bill mix of
  the same volatility.
* A portfolio passes only if it meets the goal over the whole history
  **and** from 2014 on. The other periods are shown to see whether the
  edge is steady.

Returns are monthly, so drawdowns are smaller than daily ones would be;
compare them only within this report.

Prerequisite: ``validate_combined.py --cost-model tiered``, for the
comparison with the project's own strategies. Output:
``results/long_history/long_history.md``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from equity_research.backtester.results import BacktestResults
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.logging import configure_logging
from equity_research.validation.sharpe_difference import bootstrap_sharpe_difference
from scripts.validate_combined import DAILY_RETURNS_FILE
from scripts.validate_timing import Verdict, judge, spy_mix_at_same_volatility

MONTHS_PER_YEAR = 12.0
BOOTSTRAP_BLOCK_MONTHS = 12
_BOOTSTRAP_SEED = 20261222

# Gross minus net annual return of our sleeves, tiered costs, 2014-2024.
MOMENTUM_COST_PER_YEAR = 0.0139
LOW_VOL_COST_PER_YEAR = 0.0058

MOMENTUM, LOW_VOL, HALF_AND_HALF = "Momentum", "Low volatility", "Half and half"
# The project's name for each portfolio in the daily returns file.
_PROJECT_COLUMN = {MOMENTUM: "momentum", LOW_VOL: "low_vol", HALF_AND_HALF: "combined"}

_WHOLE_HISTORY = "Whole history"
_SINCE_2014 = "From 2014 on"
_PERIODS: dict[str, tuple[str | None, str | None]] = {
    _WHOLE_HISTORY: (None, None),
    "Before 1994": (None, "1993-12-31"),
    "1994-2013": ("1994-01-01", "2013-12-31"),
    _SINCE_2014: ("2014-01-01", None),
}


@dataclass(frozen=True, slots=True)
class LongHistory:
    """Monthly returns over the months every series has."""

    portfolios: pd.DataFrame
    market: pd.Series
    cash: pd.Series
    market_name: str = "US market"

    def window(self, start: str | None, end: str | None) -> LongHistory:
        """The months from ``start`` to ``end``; ``None`` leaves a side open."""
        return replace(
            self,
            portfolios=self.portfolios.truncate(start, end),
            market=self.market.truncate(start, end),
            cash=self.cash.truncate(start, end),
        )

    def measure(self, returns: pd.Series) -> BacktestResults:
        return BacktestResults(
            daily_total_returns=returns,
            daily_excess_returns=returns - self.cash.loc[returns.index],
            daily_portfolio_value=(1.0 + returns).cumprod(),
            periods_per_year=MONTHS_PER_YEAR,
        )


def load_long_history(fetcher: FrenchDataFetcher) -> LongHistory:
    momentum = fetcher.fetch_momentum_top_decile_monthly()
    low_vol = fetcher.fetch_low_vol_decile_monthly()
    portfolios = pd.DataFrame(
        {
            MOMENTUM: momentum - MOMENTUM_COST_PER_YEAR / MONTHS_PER_YEAR,
            LOW_VOL: low_vol - LOW_VOL_COST_PER_YEAR / MONTHS_PER_YEAR,
        }
    )
    portfolios[HALF_AND_HALF] = portfolios.mean(axis=1, skipna=False)
    portfolios = portfolios.dropna()
    return LongHistory(
        portfolios=portfolios,
        market=fetcher.fetch_market_monthly().loc[portfolios.index],
        cash=fetcher.fetch_rf_monthly().loc[portfolios.index],
    )


def monthly_returns(daily: pd.DataFrame) -> pd.DataFrame:
    """Compound daily returns by calendar month, dated at month-end.

    The first month is dropped: the backtests open on its last day.
    """
    by_month = (1.0 + daily).groupby(pd.DatetimeIndex(daily.index).to_period("M")).prod() - 1.0
    by_month.index = by_month.index.to_timestamp(how="end").normalize()
    return by_month.iloc[1:]


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    history = load_long_history(FrenchDataFetcher(cache_dir=get_settings().french_cache_dir))
    project = monthly_returns(
        pd.read_csv(args.strategy_returns, index_col="date", parse_dates=True).astype("float64")
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "long_history.md"
    report_path.write_text(_render_report(history, project), encoding="utf-8")
    print(f"Long-history report written to {report_path}")
    return 0


# ----- report ------------------------------------------------------------


def _render_report(history: LongHistory, project: pd.DataFrame) -> str:
    verdicts: dict[tuple[str, str], Verdict] = {}
    period_lines: list[str] = []
    for period, (start, end) in _PERIODS.items():
        market = history.measure(history.market.truncate(start, end))
        months = market.daily_total_returns.index
        rows = [_market_row(market)]
        for name in history.portfolios.columns:
            portfolio = history.measure(history.portfolios[name].truncate(start, end))
            verdict = judge(portfolio, market, history.cash)
            verdicts[period, name] = verdict
            rows.append(_portfolio_row(name, portfolio, market, history.cash, verdict))
        period_lines += [
            f"## {period}: {months[0]:%Y-%m} to {months[-1]:%Y-%m}",
            "",
            "| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD "
            "| Sharpe vs market | Goal |",
            "|---|---|---|---|---|---|---|---|",
            *rows,
            "",
        ]

    passed = [
        name
        for name in history.portfolios.columns
        if Verdict.MISSES not in (verdicts[_WHOLE_HISTORY, name], verdicts[_SINCE_2014, name])
    ]
    return "\n".join(
        [
            "# Momentum and low volatility with delisted companies included",
            "",
            "Portfolios from the Ken French library (CRSP), after the yearly cost our own",
            f"sleeves paid: {MOMENTUM_COST_PER_YEAR:.2%} for momentum, "
            f"{LOW_VOL_COST_PER_YEAR:.2%} for low volatility. The protocol was",
            "fixed before the first run; see `scripts/validate_long_history.py`.",
            "",
            "**Passed (goal met over the whole history and from 2014 on): "
            f"{', '.join(passed) or 'none'}.**",
            "",
            "- *Mix DD* is the drawdown of the market + T-bills at the same volatility.",
            "- *Sharpe vs market* is the difference with its 95% interval. An interval that",
            "  contains zero means the difference may be noise.",
            "- Drawdowns are measured on month-ends.",
            "",
            *period_lines,
            *_project_comparison(history, project),
        ]
    )


def _market_row(market: BacktestResults) -> str:
    return (
        f"| US market | {market.annualized_return:.2%} | {market.annualized_volatility:.1%} "
        f"| {market.sharpe_ratio:.2f} | {market.max_drawdown:.1%} | {market.max_drawdown:.1%} "
        "| - | - |"
    )


def _portfolio_row(
    name: str,
    portfolio: BacktestResults,
    market: BacktestResults,
    cash: pd.Series,
    verdict: Verdict,
) -> str:
    mix = spy_mix_at_same_volatility(portfolio, market, cash)
    versus = bootstrap_sharpe_difference(
        portfolio.daily_excess_returns,
        market.daily_excess_returns,
        seed=_BOOTSTRAP_SEED,
        periods_per_year=MONTHS_PER_YEAR,
        block_length=BOOTSTRAP_BLOCK_MONTHS,
    )
    return (
        f"| {name} | {portfolio.annualized_return:.2%} | {portfolio.annualized_volatility:.1%} "
        f"| {portfolio.sharpe_ratio:.2f} | {portfolio.max_drawdown:.1%} | {mix.max_drawdown:.1%} "
        f"| {versus.difference:+.2f} [{versus.ci_low:+.2f}, {versus.ci_high:+.2f}] "
        f"| {verdict.value.replace('SPY', 'the market')} |"
    )


def _project_comparison(history: LongHistory, project: pd.DataFrame) -> list[str]:
    months = project.index
    market = history.measure(history.market.loc[months])
    rows = [
        f"| US market | - | {market.annualized_return:.2%} | - | {market.sharpe_ratio:.2f} | - |"
    ]
    for name, column in _PROJECT_COLUMN.items():
        library = history.measure(history.portfolios.loc[months, name])
        ours = history.measure(project[column])
        correlation = library.daily_total_returns.corr(ours.daily_total_returns)
        rows.append(
            f"| {name} | {ours.annualized_return:.2%} | {library.annualized_return:.2%} "
            f"| {ours.sharpe_ratio:.2f} | {library.sharpe_ratio:.2f} | {correlation:.2f} |"
        )
    return [
        f"## Our backtests against the library, {months[0]:%Y-%m} to {months[-1]:%Y-%m}",
        "",
        "Same months, both after costs. The gap mixes three things: the missing delisted",
        "companies, equal against value weighting, and the different stock universe. It is",
        "not a clean estimate of survivorship bias.",
        "",
        "| Portfolio | Return p.a., ours | Library | Sharpe, ours | Library | Correlation |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
    ]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Judge momentum and low volatility on survivorship-free portfolios."
    )
    parser.add_argument(
        "--strategy-returns",
        type=Path,
        default=Path("results/momentum_lowvol_combined_tiered") / DAILY_RETURNS_FILE,
    )
    parser.add_argument("--output-dir", type=Path, default=Path("results/long_history"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
