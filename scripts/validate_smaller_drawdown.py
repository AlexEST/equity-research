"""Can the return of simply holding the index be approached with a
smaller drawdown, at the index's own Sharpe ratio or better?

Protocol, fixed on 2026-12-23 before any number below was computed:

* **Index**: the value-weighted US market, daily since July 1926 (Ken
  French library, built on CRSP, delisted companies included).
* **Five portfolios, no variants.** Two rules from ``validate_timing.py``
  as they are: the ten-month trend and the 12% volatility target, never
  borrowing. The same volatility rule aimed at 16%, the usual round
  figure for the long-run volatility of US stocks, borrowing up to half
  of the capital in calm months. 60% index and 40% ten-year Treasuries.
  The same mix held at one and a half times the capital (90/60).
* **Goal**: a Sharpe at least the index's, with a drawdown smaller than
  both the index's and that of an index + T-bill mix of the same
  volatility, which anyone gets for free. The return is *close* when it
  is at most one point a year below the index's.
* **A portfolio passes** only if it meets the goal in each of three
  periods that do not overlap: before 1994, 1994-2013, from 2014 on. It
  answers the question in full only if its return is close in each too.
* **What was already known**: ``market_timing.md`` had tried the first
  two rules on SPY from 1994 on. For them only the years before 1994
  are a fresh test. Nothing with bonds or borrowing had been computed.

Costs: the timing rules pay the ETF spread on what they trade. Borrowed
money costs the T-bill rate plus one point a year. The stock/bond weights
are reset daily and free of charge; index, bonds and all portfolios
ignore fund fees and taxes.

Limits: bond returns are derived from yields (``data.factors.treasury``).
Until 1952 the exchange also traded on Saturdays; yearly figures use the
real number of sessions, but the volatility rules keep 252 a year, so
they invest up to 8% more in those years than their target implies.

Added after the first run, as description only: the whole history in one
row per portfolio, and the index with a fixed share in T-bills. Neither
counts towards the goal.

Output: ``results/smaller_drawdown/smaller_drawdown.md``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from equity_research.backtester.costs import TransactionCostConfig
from equity_research.backtester.rates import TRADING_DAYS_PER_YEAR
from equity_research.backtester.results import BacktestResults
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.factors.treasury import fetch_ten_year_yields, par_bond_returns
from equity_research.logging import configure_logging
from equity_research.portfolio.market_timing import (
    fill_next_session,
    time_portfolio,
    trend_exposure,
    vol_target_exposure,
)
from equity_research.validation.sharpe_difference import bootstrap_sharpe_difference
from scripts.validate_timing import (
    Market,
    keeps_sharpe_with_smaller_drawdown,
    spy_mix_at_same_volatility,
)

# The trend needs ten month-ends; every rule has a decision by then.
_FIRST_TIMED_DAY = pd.Timestamp("1927-07-01")
_TREND_MONTHS = 10
_VOL_LOOKBACK_DAYS = 21
_CAUTIOUS_VOL_TARGET = 0.12
_INDEX_LIKE_VOL_TARGET = 0.16
_MAX_EXPOSURE = 1.5
_STOCK_SHARE = 0.60
_BORROWING_SPREAD_PER_YEAR = 0.01
_ROUND_TRIP_BPS = TransactionCostConfig().cost_bps_round_trip

_CLOSE_RETURN_GAP = 0.01
_INDEX_SHARES = (1.0, 0.9, 0.8, 0.7, 0.6)
_BOOTSTRAP_SEED = 20261223
_DAYS_PER_YEAR = 365.25

type Periods = dict[str, tuple[str | None, str | None]]
_PERIODS: Periods = {
    "Before 1994": (None, "1993-12-31"),
    "1994-2013": ("1994-01-01", "2013-12-31"),
    "From 2014 on": ("2014-01-01", None),
}
_WHOLE_HISTORY: Periods = {"Whole history": (None, None)}


@dataclass(frozen=True, slots=True)
class Comparison:
    """A portfolio and the index over the same days."""

    name: str
    period: str
    portfolio: BacktestResults
    index: BacktestResults
    index_mix: BacktestResults
    meets_goal: bool

    @property
    def return_gap(self) -> float:
        return self.portfolio.annualized_return - self.index.annualized_return

    @property
    def is_close(self) -> bool:
        return self.return_gap >= -_CLOSE_RETURN_GAP


def build_portfolios(index: pd.Series, bonds: pd.Series, cash: pd.Series) -> dict[str, pd.Series]:
    """Daily returns of the five portfolios, each from its first possible day."""
    market = Market(spy=index, cash=cash)
    trend = trend_exposure(index, market.month_ends, months=_TREND_MONTHS)
    cautious = vol_target_exposure(
        index,
        market.month_ends,
        annual_vol_target=_CAUTIOUS_VOL_TARGET,
        lookback_days=_VOL_LOOKBACK_DAYS,
    )
    index_like = vol_target_exposure(
        index,
        market.month_ends,
        annual_vol_target=_INDEX_LIKE_VOL_TARGET,
        lookback_days=_VOL_LOOKBACK_DAYS,
        max_exposure=_MAX_EXPOSURE,
    )
    balanced = (_STOCK_SHARE * index + (1.0 - _STOCK_SHARE) * bonds).dropna()
    always_borrowed = pd.Series(_MAX_EXPOSURE, index=balanced.index)
    return {
        "Trend, 10 months": _timed(trend, market),
        "Volatility target 12%": _timed(cautious, market),
        "Volatility target 16%, up to 150%": _timed(index_like, market),
        "60/40": balanced,
        "90/60 (60/40 at 150%)": _MAX_EXPOSURE * balanced
        + (1.0 - _MAX_EXPOSURE) * cash.loc[balanced.index]
        - _borrowing_cost(always_borrowed),
    }


def compare(
    name: str, returns: pd.Series, market: Market, periods: Periods = _PERIODS
) -> list[Comparison]:
    """``returns`` against the index on the same days, period by period."""
    comparisons = []
    for period, (start, end) in periods.items():
        portfolio = _measure(returns.truncate(start, end), market.cash)
        index = _measure(market.spy.loc[portfolio.daily_total_returns.index], market.cash)
        comparisons.append(
            Comparison(
                name=name,
                period=period,
                portfolio=portfolio,
                index=index,
                index_mix=spy_mix_at_same_volatility(portfolio, index, market.cash),
                meets_goal=keeps_sharpe_with_smaller_drawdown(portfolio, index, market.cash),
            )
        )
    return comparisons


def index_with_t_bills(market: Market, index_share: float) -> dict[str, BacktestResults]:
    """The index with the rest in T-bills, reset daily, by period."""
    mix = (index_share * market.spy + (1.0 - index_share) * market.cash).truncate(_FIRST_TIMED_DAY)
    return {
        period: _measure(mix.truncate(start, end), market.cash)
        for period, (start, end) in _PERIODS.items()
    }


def _timed(decisions: pd.Series, market: Market) -> pd.Series:
    timed = time_portfolio(
        market.spy.truncate(_FIRST_TIMED_DAY),
        fill_next_session(decisions, market.sessions),
        market.cash,
        round_trip_bps=_ROUND_TRIP_BPS,
    )
    return timed.returns - _borrowing_cost(timed.exposure)


def _borrowing_cost(exposure: pd.Series) -> pd.Series:
    borrowed = (exposure - 1.0).clip(lower=0.0)
    return borrowed * _BORROWING_SPREAD_PER_YEAR / TRADING_DAYS_PER_YEAR


def _measure(returns: pd.Series, cash: pd.Series) -> BacktestResults:
    years = (returns.index[-1] - returns.index[0]).days / _DAYS_PER_YEAR
    return BacktestResults(
        daily_total_returns=returns,
        daily_excess_returns=returns - cash.loc[returns.index],
        daily_portfolio_value=(1.0 + returns).cumprod(),
        periods_per_year=len(returns) / years,
    )


def load_market(fetcher: FrenchDataFetcher) -> Market:
    """The index and T-bills by day. Each month's T-bill return is spread
    evenly over its sessions."""
    excess = fetcher.fetch_market_excess_daily()
    months = pd.DatetimeIndex(excess.index).to_period("M")
    monthly = fetcher.fetch_rf_monthly()
    monthly.index = pd.DatetimeIndex(monthly.index).to_period("M")
    sessions_in_month = excess.groupby(months).transform("size")
    cash = pd.Series(monthly.loc[months].to_numpy(), excess.index) / sessions_in_month
    return Market(spy=excess + cash, cash=cash)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    market = load_market(FrenchDataFetcher(cache_dir=settings.french_cache_dir))
    yields = fetch_ten_year_yields(settings.fred_cache_dir)
    # A day without a quote keeps the last yield.
    on_sessions = yields.reindex(market.sessions, method="ffill").dropna()
    portfolios = build_portfolios(market.spy, par_bond_returns(on_sessions), market.cash)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "smaller_drawdown.md"
    tested = [compare(name, returns, market) for name, returns in portfolios.items()]
    whole = [
        comparison
        for name, returns in portfolios.items()
        for comparison in compare(name, returns, market, _WHOLE_HISTORY)
    ]
    report_path.write_text(
        "\n".join([*_render_test(tested), *_render_description(whole, market)]), encoding="utf-8"
    )
    print(f"Smaller-drawdown report written to {report_path}")
    return 0


# ----- report ------------------------------------------------------------


def _render_test(by_portfolio: list[list[Comparison]]) -> list[str]:
    passed = [periods[0].name for periods in by_portfolio if all(c.meets_goal for c in periods)]
    in_full = [
        periods[0].name
        for periods in by_portfolio
        if all(c.meets_goal and c.is_close for c in periods)
    ]
    lines = [
        "# The return of the index with a smaller drawdown",
        "",
        "The protocol was fixed before the first run; see",
        "`scripts/validate_smaller_drawdown.py`. Index: all US stocks, value-weighted,",
        "delisted companies included.",
        "",
        "**Index Sharpe or better with a smaller drawdown in all three periods: "
        f"{', '.join(passed) or 'none'}.**",
        f"**The same, and at most {_CLOSE_RETURN_GAP:.0%} a year less return: "
        f"{', '.join(in_full) or 'none'}.**",
        "",
        "- *Return*, *Sharpe* and *Max DD* show the portfolio, then the index on the same days.",
        "- *Mix DD* is the drawdown of the index + T-bills at the portfolio's volatility.",
        "- *Sharpe difference* has its 95% interval. An interval that contains zero means",
        "  the difference may be noise.",
        "",
    ]
    for same_period in zip(*by_portfolio, strict=True):
        lines += [f"## {same_period[0].period}", "", *_table(same_period)]
    return lines


def _render_description(whole: list[Comparison], market: Market) -> list[str]:
    lines = [
        "## Whole history",
        "",
        "Added after the first run; not part of the test.",
        "",
        *_table(whole),
        "## The index with T-bills",
        "",
        "Added after the first run; not part of the test. Return a year and max drawdown.",
        "The Sharpe is the index's own at every share.",
        "",
        f"| Index share | {' | '.join(_PERIODS)} |",
        "|---|" + "---|" * len(_PERIODS),
    ]
    for share in _INDEX_SHARES:
        cells = (
            f"{mix.annualized_return:.2%}, {mix.max_drawdown:.1%}"
            for mix in index_with_t_bills(market, share).values()
        )
        lines.append(f"| {share:.0%} | {' | '.join(cells)} |")
    return [*lines, ""]


def _table(comparisons: Iterable[Comparison]) -> list[str]:
    return [
        "| Portfolio | From | To | Return p.a. | Vol | Sharpe | Max DD | Mix DD "
        "| Sharpe difference | Goal | Return close |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        *(_row(comparison) for comparison in comparisons),
        "",
    ]


def _row(comparison: Comparison) -> str:
    ours, index = comparison.portfolio, comparison.index
    days = ours.daily_total_returns.index
    versus = bootstrap_sharpe_difference(
        ours.daily_excess_returns,
        index.daily_excess_returns,
        seed=_BOOTSTRAP_SEED,
        periods_per_year=ours.periods_per_year,
    )
    return (
        f"| {comparison.name} | {days[0]:%Y-%m} | {days[-1]:%Y-%m} "
        f"| {ours.annualized_return:.2%} / {index.annualized_return:.2%} "
        f"| {ours.annualized_volatility:.1%} / {index.annualized_volatility:.1%} "
        f"| {ours.sharpe_ratio:.2f} / {index.sharpe_ratio:.2f} "
        f"| {ours.max_drawdown:.1%} / {index.max_drawdown:.1%} "
        f"| {comparison.index_mix.max_drawdown:.1%} "
        f"| {versus.difference:+.2f} [{versus.ci_low:+.2f}, {versus.ci_high:+.2f}] "
        f"| {'yes' if comparison.meets_goal else 'no'} "
        f"| {'yes' if comparison.is_close else 'no'} ({comparison.return_gap:+.1%}) |"
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Look for the index's return with a smaller drawdown."
    )
    parser.add_argument("--output-dir", type=Path, default=Path("results/smaller_drawdown"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
