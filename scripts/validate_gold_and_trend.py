"""Do gold and trend following make the drawdown of the blend smaller?

Protocol, fixed on 2026-12-28 before any return of gold or of the trend
factor was computed:

* **Four fifths stay in stocks.** One fifth leaves the blend; Hurst, Ooi
  and Pedersen (2017) move the same share of a stock and bond portfolio
  into trend following. The mix that decides holds 80% blend, 10% gold and
  10% trend. A fifth in one of the two alone is shown and does not count.
* **What it has to beat** is the blend with that fifth in T-bills. Cash
  makes any drawdown smaller at an unchanged Sharpe, and it is free.
* **It helps** if both its Sharpe is higher and its drawdown smaller than
  with T-bills, in each of four tests: the Ken French library's half
  momentum, half low volatility before 1994, in 1994-2013 and from 2014
  on, and the project's own blend with market-cap weights, 2014-02 to
  2026-04.
* **It is proven** if the 95% interval of the Sharpe difference over the
  library's whole span lies above zero.
* **The goal is reached** if in all four tests the Sharpe is at least the
  index's, with a drawdown smaller than both the index's and that of the
  index + T-bill mix of the same volatility.
* **What follows**: the mix is recommended only if it helps. Otherwise the
  idea is closed; no other shares are tried.

What was already known. Gold rose a lot in the years before this study;
it is tested partly because of that, so its good recent years prove little.
Trend following did well in 2008 and 2022 and poorly for much of the
2010s. The factor was published in 2012 because it had worked since 1985,
so only the later years are a fair test of it. The paper's table of trend
returns by decade was seen while looking up fees. That 60/40 did not reach
the goal is in ``smaller_drawdown.md``.

Assumptions:

* Gold is the GLD fund after its fee. Before December 2004 it is the World
  Bank's average price of each month, which understates its swings.
* A trend fund earns T-bills plus AQR's factor, less 1% a year for trading
  (a guess: the factor is before costs and its turnover is not published)
  and the paper's fees of 2% a year and 20% of new gains.
* The shares are reset monthly, free of charge. Taxes are ignored.
* Returns are monthly, so drawdowns are measured on month-ends.
* The own blend lacks companies that no longer trade.

Prerequisite: ``validate_combined.py`` with market-cap weights, see
``validate_blend.py``.
Output: ``results/gold_and_trend/gold_and_trend.md``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.factors.gold import fetch_gold_fund_monthly
from equity_research.data.factors.trend import (
    FundFees,
    after_fund_fees,
    fetch_trend_excess_monthly,
)
from equity_research.logging import configure_logging
from scripts.validate_accounting_factors import (
    SEPARATE_PERIODS,
    Comparison,
    Contest,
    compare,
    comparison_section,
    yes_no,
)
from scripts.validate_blend import COMBINED, load_daily_returns, load_market
from scripts.validate_long_history import (
    HALF_AND_HALF,
    MONTHS_PER_YEAR,
    LongHistory,
    load_long_history,
    monthly_returns,
)

BLEND, GOLD, TREND = "Blend alone", "Gold alone", "Trend alone"
WITH_CASH = "80% blend, 20% cash"
WITH_GOLD = "80% blend, 20% gold"
WITH_TREND = "80% blend, 20% trend"
WITH_BOTH = "80% blend, 10% gold, 10% trend"
_CONTEST = Contest(deciding=WITH_BOTH, baseline=WITH_CASH)

_CASH = "cash"
_MIXES = {
    WITH_CASH: {BLEND: 0.8, _CASH: 0.2},
    WITH_GOLD: {BLEND: 0.8, GOLD: 0.2},
    WITH_TREND: {BLEND: 0.8, TREND: 0.2},
    WITH_BOTH: {BLEND: 0.8, GOLD: 0.1, TREND: 0.1},
}
_TREND_TRADING_COST_PER_YEAR = 0.01
_TREND_FEES = FundFees(management_per_year=0.02, performance_share=0.20)


@dataclass(frozen=True, slots=True)
class Decision:
    helps: bool
    is_proven: bool
    reaches_goal: bool


def trend_fund_returns(excess: pd.Series, cash: pd.Series) -> pd.Series:
    """What an investor keeps of the trend factor."""
    before_fees = excess + cash - _TREND_TRADING_COST_PER_YEAR / MONTHS_PER_YEAR
    return after_fund_fees(before_fees.dropna(), _TREND_FEES)


def build_mixes(stocks: LongHistory, blend: str, diversifiers: pd.DataFrame) -> LongHistory:
    """The blend, its mixes and the diversifiers (columns ``GOLD`` and
    ``TREND``), over the months every series has."""
    parts = diversifiers.assign(**{BLEND: stocks.portfolios[blend], _CASH: stocks.cash}).dropna()
    return LongHistory(
        portfolios=pd.DataFrame(
            {BLEND: parts[BLEND], **mix_returns(parts, _MIXES), **parts[[GOLD, TREND]]}
        ),
        market=stocks.market.loc[parts.index],
        cash=parts[_CASH],
        market_name=stocks.market_name,
    )


def mix_returns(parts: pd.DataFrame, mixes: Mapping[str, Mapping[str, float]]) -> pd.DataFrame:
    """Each mix holds its shares of the columns of ``parts``, reset monthly."""
    return pd.DataFrame(
        {
            name: sum(share * parts[part] for part, share in shares.items())
            for name, shares in mixes.items()
        }
    )


def decide(library: LongHistory, own_blend: LongHistory) -> Decision:
    tests = [*(library.window(*bounds) for bounds in SEPARATE_PERIODS.values()), own_blend]
    return Decision(
        helps=all(_helps(test) for test in tests),
        is_proven=_contest(library).versus_baseline.ci_low > 0.0,
        reaches_goal=all(_contest(test).meets_goal for test in tests),
    )


def _helps(history: LongHistory) -> bool:
    contest = _contest(history)
    with_cash = history.measure(history.portfolios[WITH_CASH])
    return (
        contest.versus_baseline.difference > 0.0
        and contest.portfolio.max_drawdown > with_cash.max_drawdown
    )


def _contest(history: LongHistory) -> Comparison:
    return compare(history, _CONTEST.deciding, _CONTEST.baseline)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    fetcher = FrenchDataFetcher(cache_dir=settings.french_cache_dir)
    diversifiers = pd.DataFrame(
        {
            GOLD: fetch_gold_fund_monthly(settings.gold_cache_dir),
            TREND: trend_fund_returns(
                fetch_trend_excess_monthly(settings.aqr_cache_dir), fetcher.fetch_rf_monthly()
            ),
        }
    )
    library = build_mixes(load_long_history(fetcher), HALF_AND_HALF, diversifiers)
    own_blend = build_mixes(load_own_blend(args.own_returns, fetcher), COMBINED, diversifiers)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "gold_and_trend.md"
    report_path.write_text(_render_report(library, own_blend), encoding="utf-8")
    print(f"Gold-and-trend report written to {report_path}")
    return 0


def load_own_blend(path: Path, fetcher: FrenchDataFetcher) -> LongHistory:
    """The project's blend next to SPY, whole months only."""
    daily = load_daily_returns(path)
    spy = load_market(pd.DatetimeIndex(daily.index), fetcher).spy
    # The prices end within a month.
    monthly = monthly_returns(pd.DataFrame({COMBINED: daily[COMBINED], "spy": spy})).iloc[:-1]
    return LongHistory(
        portfolios=monthly[[COMBINED]],
        market=monthly["spy"],
        cash=fetcher.fetch_rf_monthly().loc[monthly.index],
        market_name="SPY",
    )


def _render_report(library: LongHistory, own_blend: LongHistory) -> str:
    decision = decide(library, own_blend)
    lines = [
        "# Gold and trend following next to the blend",
        "",
        "The protocol was fixed before the first run; see",
        "`scripts/validate_gold_and_trend.py`. One mix decides: 80% blend, 10% gold, 10%",
        "trend, against the same blend with 20% in T-bills.",
        "",
        "- **It helps** (higher Sharpe and smaller drawdown than with T-bills in all four "
        f"tests): **{yes_no(decision.helps)}**",
        "- **Proven** (95% interval over the library's whole span above zero): "
        f"**{yes_no(decision.is_proven)}**",
        "- **Goal reached** (Sharpe of the index or better with a smaller drawdown, in all "
        f"four tests): **{yes_no(decision.reaches_goal)}**",
        "",
        "*Mix DD* is the drawdown of the index + T-bills at the portfolio's volatility.",
        "Differences of Sharpe come with their 95% interval; one that contains zero may be",
        "noise. Drawdowns are measured on month-ends. The trend fund is after assumed",
        "trading costs and fees.",
        "",
    ]
    for period, bounds in SEPARATE_PERIODS.items():
        lines += comparison_section(f"Library blend, {period}", library.window(*bounds), _CONTEST)
    lines += comparison_section("Own blend, market-cap weights", own_blend, _CONTEST)
    lines += comparison_section("Library blend, whole span", library, _CONTEST)
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test gold and trend following next to the blend.")
    parser.add_argument(
        "--own-returns", type=Path, default=Path("results/blend_vs_spy/cap/daily_returns.csv")
    )
    parser.add_argument("--output-dir", type=Path, default=Path("results/gold_and_trend"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
