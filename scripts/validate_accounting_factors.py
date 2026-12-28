"""Does adding profitability and value improve the blend of momentum and
low volatility?

Both of the project's signals look at prices only. Profitability and
value come from company accounts, so they may be wrong at other times,
which is what makes a blend steadier than its parts.

Protocol, fixed on 2026-12-28 before any number below was computed:

* **Data**: ready-made portfolios of the Ken French library (CRSP and
  Compustat, delisted companies included), monthly since July 1963.
  Profitability is the tenth of US stocks with the highest operating
  profit to book equity, value the tenth with the highest book to market
  equity. Both are value-weighted and re-formed each June on accounts of
  the previous calendar year. Momentum, low volatility and their half
  and half are those of ``validate_long_history.py``.
* **Three combinations, no variants**, equal parts reset monthly: thirds
  with profitability, thirds with value, quarters of all four. **Only the
  quarters decide.** The thirds show which idea does the work; picking
  the best of three afterwards would find a winner by chance too often.
* **The blend is improved** if the quarters have a higher Sharpe than
  the half and half over the whole history **and** from 2014 on. The
  improvement is **proven** only if the 95% interval of the difference
  over the whole history lies above zero.
* **The goal is reached** if the quarters have a Sharpe at least the
  market's, with a drawdown smaller than both the market's and that of
  the market + T-bill mix of the same volatility, in each of three
  periods that do not overlap: before 1994, 1994-2013, from 2014 on.
* **Not proven is not disproven**: on made-up returns, parts as good as
  the old ones and independent of them often failed to show an
  improvement over the same number of months.
* **What follows**: the signals are built on the project's own data only
  if the blend is improved.
* **What was already known**: that both ideas paid is published (value in
  1992, profitability in 2013), and that value lagged for much of
  2007-2020 is common knowledge. So the early years flatter them, and
  the years from 2014 on say the most. The results of momentum, low
  volatility and their half and half had been seen. No combination with
  profitability or value had been computed.

Costs: momentum and low volatility pay what our own sleeves paid. The
library does not publish the turnover of the two new portfolios; they
are charged the low-volatility cost. That is on the high side: re-forming
once a year replaces a portfolio at most once a year. Resetting the parts
to equal weights is free in every blend; the market pays nothing.

Returns are monthly, so drawdowns are smaller than daily ones would be;
compare them only within this report.

Output: ``results/accounting_factors/accounting_factors.md``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from equity_research.backtester.results import BacktestResults
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.logging import configure_logging
from equity_research.validation.sharpe_difference import (
    SharpeDifference,
    bootstrap_sharpe_difference,
)
from scripts.validate_long_history import (
    BOOTSTRAP_BLOCK_MONTHS,
    HALF_AND_HALF,
    LOW_VOL,
    LOW_VOL_COST_PER_YEAR,
    MOMENTUM,
    MONTHS_PER_YEAR,
    LongHistory,
    load_long_history,
)
from scripts.validate_timing import (
    keeps_sharpe_with_smaller_drawdown,
    spy_mix_at_same_volatility,
)

ACCOUNTING_COST_PER_YEAR = LOW_VOL_COST_PER_YEAR
_BOOTSTRAP_SEED = 20261228

PROFITABILITY, VALUE = "Profitability", "Value"
QUARTERS = "Quarters of all four"
_COMBINATIONS: dict[str, tuple[str, ...]] = {
    "Thirds with profitability": (MOMENTUM, LOW_VOL, PROFITABILITY),
    "Thirds with value": (MOMENTUM, LOW_VOL, VALUE),
    QUARTERS: (MOMENTUM, LOW_VOL, PROFITABILITY, VALUE),
}

_WHOLE_HISTORY = "Whole history"
_SINCE_2014 = "From 2014 on"
_SEPARATE_PERIODS: dict[str, tuple[str | None, str | None]] = {
    "Before 1994": (None, "1993-12-31"),
    "1994-2013": ("1994-01-01", "2013-12-31"),
    _SINCE_2014: ("2014-01-01", None),
}
_PERIODS = {_WHOLE_HISTORY: (None, None), **_SEPARATE_PERIODS}


@dataclass(frozen=True, slots=True)
class Contest:
    """The portfolio that decides a study and the one it has to beat."""

    deciding: str
    baseline: str


_CONTEST = Contest(deciding=QUARTERS, baseline=HALF_AND_HALF)


@dataclass(frozen=True, slots=True)
class Comparison:
    """A portfolio against the market and a baseline portfolio, same months."""

    portfolio: BacktestResults
    market_mix: BacktestResults
    versus_market: SharpeDifference
    versus_baseline: SharpeDifference
    meets_goal: bool


@dataclass(frozen=True, slots=True)
class Decision:
    improves_blend: bool
    is_proven: bool
    reaches_goal: bool


def add_accounting_factors(
    history: LongHistory, profitability: pd.Series, value: pd.Series
) -> LongHistory:
    """``history`` with the two new portfolios, after costs, and the
    three combinations, over the months every series has."""
    cost = ACCOUNTING_COST_PER_YEAR / MONTHS_PER_YEAR
    portfolios = history.portfolios.assign(
        **{PROFITABILITY: profitability - cost, VALUE: value - cost}
    ).dropna()
    for name, parts in _COMBINATIONS.items():
        portfolios[name] = portfolios[list(parts)].mean(axis=1)
    return LongHistory(
        portfolios=portfolios,
        market=history.market.loc[portfolios.index],
        cash=history.cash.loc[portfolios.index],
    )


def compare(history: LongHistory, name: str, baseline: str) -> Comparison:
    portfolio = history.measure(history.portfolios[name])
    market = history.measure(history.market)
    return Comparison(
        portfolio=portfolio,
        market_mix=spy_mix_at_same_volatility(portfolio, market, history.cash),
        versus_market=_sharpe_difference(portfolio, market),
        versus_baseline=_sharpe_difference(
            portfolio, history.measure(history.portfolios[baseline])
        ),
        meets_goal=keeps_sharpe_with_smaller_drawdown(portfolio, market, history.cash),
    )


def decide(history: LongHistory) -> Decision:
    """The verdict of the protocol; only the quarters count."""
    by_period = {
        period: compare(history.window(*bounds), _CONTEST.deciding, _CONTEST.baseline)
        for period, bounds in _PERIODS.items()
    }
    whole = by_period[_WHOLE_HISTORY].versus_baseline
    recent = by_period[_SINCE_2014].versus_baseline
    return Decision(
        improves_blend=whole.difference > 0.0 and recent.difference > 0.0,
        is_proven=whole.ci_low > 0.0,
        reaches_goal=all(by_period[period].meets_goal for period in _SEPARATE_PERIODS),
    )


def _sharpe_difference(portfolio: BacktestResults, benchmark: BacktestResults) -> SharpeDifference:
    return bootstrap_sharpe_difference(
        portfolio.daily_excess_returns,
        benchmark.daily_excess_returns,
        seed=_BOOTSTRAP_SEED,
        periods_per_year=MONTHS_PER_YEAR,
        block_length=BOOTSTRAP_BLOCK_MONTHS,
    )


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    fetcher = FrenchDataFetcher(cache_dir=get_settings().french_cache_dir)
    history = add_accounting_factors(
        load_long_history(fetcher),
        profitability=fetcher.fetch_profitability_top_decile_monthly(),
        value=fetcher.fetch_value_top_decile_monthly(),
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "accounting_factors.md"
    report_path.write_text(_render_report(history), encoding="utf-8")
    print(f"Accounting-factors report written to {report_path}")
    return 0


# ----- report ------------------------------------------------------------


def _render_report(history: LongHistory) -> str:
    decision = decide(history)
    lines = [
        "# Profitability and value next to momentum and low volatility",
        "",
        "Portfolios from the Ken French library, delisted companies included, after costs.",
        "The protocol was fixed before the first run; see",
        "`scripts/validate_accounting_factors.py`. Only the quarters of all four decide.",
        "",
        f"- **Blend improved** (higher Sharpe than the half and half over the whole history "
        f"and from 2014 on): **{yes_no(decision.improves_blend)}**",
        f"- **Improvement proven** (95% interval over the whole history above zero): "
        f"**{yes_no(decision.is_proven)}**",
        f"- **Goal reached** (Sharpe of the market or better with a smaller drawdown, in all "
        f"three separate periods): **{yes_no(decision.reaches_goal)}**",
        "",
        "*Mix DD* is the drawdown of the market + T-bills at the portfolio's volatility.",
        "Differences of Sharpe come with their 95% interval; one that contains zero may be",
        "noise. Drawdowns are measured on month-ends.",
        "",
    ]
    for period, bounds in _PERIODS.items():
        lines += comparison_section(period, history.window(*bounds), _CONTEST)
    return "\n".join([*lines, *_correlation_section(history)])


def comparison_section(title: str, history: LongHistory, contest: Contest) -> list[str]:
    """Every portfolio of ``history`` against its market and the baseline."""
    market = history.measure(history.market)
    months = history.market.index
    return [
        f"## {title}: {months[0]:%Y-%m} to {months[-1]:%Y-%m}",
        "",
        "| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs market "
        f"| Sharpe vs {contest.baseline.lower()} | Goal |",
        "|---|---|---|---|---|---|---|---|---|",
        f"| {history.market_name} | {_figures(market)} | {market.max_drawdown:.1%} | - | - | - |",
        *(
            _row(name, compare(history, name, contest.baseline), contest)
            for name in history.portfolios.columns
        ),
        "",
    ]


def _row(name: str, comparison: Comparison, contest: Contest) -> str:
    label = f"**{name}**" if name == contest.deciding else name
    versus_baseline = "-" if name == contest.baseline else _interval(comparison.versus_baseline)
    return (
        f"| {label} | {_figures(comparison.portfolio)} "
        f"| {comparison.market_mix.max_drawdown:.1%} | {_interval(comparison.versus_market)} "
        f"| {versus_baseline} | {yes_no(comparison.meets_goal)} |"
    )


def _figures(measured: BacktestResults) -> str:
    return (
        f"{measured.annualized_return:.2%} | {measured.annualized_volatility:.1%} "
        f"| {measured.sharpe_ratio:.2f} | {measured.max_drawdown:.1%}"
    )


def _interval(versus: SharpeDifference) -> str:
    return f"{versus.difference:+.2f} [{versus.ci_low:+.2f}, {versus.ci_high:+.2f}]"


def yes_no(passed: bool) -> str:
    return "yes" if passed else "no"


def _correlation_section(history: LongHistory) -> list[str]:
    parts = list(_COMBINATIONS[QUARTERS])
    correlations = history.portfolios[parts].sub(history.market, axis=0).corr()
    return [
        "## Do the parts win at different times?",
        "",
        "Correlation of the monthly returns over the market, whole history. The lower, the",
        "more a blend gains.",
        "",
        f"| | {' | '.join(parts)} |",
        "|---|" + "---|" * len(parts),
        *(
            f"| {name} | {' | '.join(f'{correlations.loc[name, other]:+.2f}' for other in parts)} |"
            for name in parts
        ),
        "",
    ]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Test profitability and value next to momentum and low volatility."
    )
    parser.add_argument("--output-dir", type=Path, default=Path("results/accounting_factors"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
