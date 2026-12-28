"""Does a plain index fund with some gold and trend following fall less?

``validate_real_funds.py`` failed because its momentum and low-volatility
funds trailed the index. This study leaves them out: 80% index, 10% gold,
10% trend, reset monthly.

Protocol, fixed on 2026-12-28 before the Sharpe ratio or the drawdown of
this mix was computed on the history used here:

* **Four tests.** In dollars since 1985, split into the usual periods:
  before 1994, 1994-2013 and from 2014 on. In euros since the euro began,
  1999, because its owner would hold it in euros.
* **It holds up** if, over the whole span in dollars and over the whole
  span in euros, it earns at most one point a year less than the index and
  its drawdown is at least a quarter smaller. These are the bars of
  ``validate_real_funds.py``.
* **The goal is reached** if in all four tests the Sharpe is at least the
  index's, with a drawdown smaller than both the index's and that of the
  index + cash mix of the same volatility. That is what the mix has to add
  to simply holding less of the index.
* **It is proven** if the 95% interval of the Sharpe difference against the
  index over the whole span in dollars lies above zero.
* **What follows**: the mix is worth holding instead of the index only if
  it holds up and reaches the goal. No other shares are tried.

What was already known. The mix was found by looking: with real funds since
2017 in euros and since 2013 in dollars it returned 13.80% and 12.98% a
year with drawdowns of -14.5% and -17.2% (index 14.89%, -17.6% and 14.21%,
-23.9%), and that is why it is tested. The returns of the index, of gold
and of the trend fund in each period in dollars are in
``gold_and_trend.md``. From them one can work out that the mix trails the
index by well under a point a year over the whole span and by more than
one since 2014; hence the periods are not asked for the return. Its Sharpe
ratios, its drawdowns before 2013 and everything in euros before 2017 were
not known.

Assumptions:

* The index is the US stock market of the Ken French library, dividends
  included and free of charge. An S&P 500 fund follows it closely.
* Gold and the trend fund are those of ``validate_gold_and_trend.py``: the
  monthly average price before December 2004, and AQR's factor plus cash
  after assumed trading costs and fees.
* In euros the index and gold are not hedged, the trend fund is, like the
  classes sold in Europe. Gold's average prices meet month-end exchange
  rates until 2004, which adds noise.
* The shares are reset monthly, free of charge. Taxes are ignored.
* Returns are monthly, so drawdowns are measured on month-ends.

Output: ``results/index_gold_trend/index_gold_trend.md``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from equity_research.config import Settings, get_settings
from equity_research.data.factors.ecb import (
    fetch_dollars_per_euro_monthly,
    fetch_euro_cash_monthly,
)
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.factors.gold import fetch_gold_fund_monthly
from equity_research.data.factors.trend import fetch_trend_excess_monthly
from equity_research.logging import configure_logging
from scripts.validate_accounting_factors import (
    SEPARATE_PERIODS,
    Contest,
    compare,
    comparison_section,
    yes_no,
)
from scripts.validate_gold_and_trend import GOLD, TREND, mix_returns, trend_fund_returns
from scripts.validate_long_history import LongHistory
from scripts.validate_real_funds import cuts_drawdown, keeps_return

INDEX, CASH = "index", "cash"
WITH_CASH = "80% index, 20% cash"
WITH_BOTH = "80% index, 10% gold, 10% trend"
_MIXES = {
    WITH_CASH: {INDEX: 0.8, CASH: 0.2},
    WITH_BOTH: {INDEX: 0.8, GOLD: 0.1, TREND: 0.1},
}
_CONTEST = Contest(deciding=WITH_BOTH, baseline=WITH_CASH)


@dataclass(frozen=True, slots=True)
class Decision:
    holds_up_in_dollars: bool
    holds_up_in_euros: bool
    reaches_goal: bool
    is_proven: bool

    @property
    def is_worth_holding(self) -> bool:
        return self.holds_up_in_dollars and self.holds_up_in_euros and self.reaches_goal


def build_test(returns: pd.DataFrame, index_name: str) -> LongHistory:
    """The mixes over the months in which every part has a return.

    ``returns`` has the columns ``INDEX``, ``GOLD``, ``TREND`` and ``CASH``.
    """
    complete = returns.dropna()
    return LongHistory(
        portfolios=pd.DataFrame({**mix_returns(complete, _MIXES), **complete[[GOLD, TREND]]}),
        market=complete[INDEX],
        cash=complete[CASH],
        market_name=index_name,
    )


def decide(in_dollars: LongHistory, in_euros: LongHistory) -> Decision:
    tests = [*(in_dollars.window(*bounds) for bounds in SEPARATE_PERIODS.values()), in_euros]
    over_all = compare(in_dollars, _CONTEST.deciding, _CONTEST.baseline)
    return Decision(
        holds_up_in_dollars=_holds_up(in_dollars),
        holds_up_in_euros=_holds_up(in_euros),
        reaches_goal=all(
            compare(test, _CONTEST.deciding, _CONTEST.baseline).meets_goal for test in tests
        ),
        is_proven=over_all.versus_market.ci_low > 0.0,
    )


def _holds_up(history: LongHistory) -> bool:
    mix = history.measure(history.portfolios[WITH_BOTH])
    index = history.measure(history.market)
    return keeps_return(mix, index) and cuts_drawdown(mix, index)


def in_euros(dollar_returns: pd.Series, dollars_per_euro: pd.Series) -> pd.Series:
    """What a holder in euros earns on something priced in dollars."""
    return (1.0 + dollar_returns) / (1.0 + dollars_per_euro.pct_change()) - 1.0


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    dollars = build_test(load_dollar_returns(settings), "US market")
    euros = build_test(load_euro_returns(settings), "US market in euros")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "index_gold_trend.md"
    report_path.write_text(_render_report(dollars, euros), encoding="utf-8")
    print(f"Index, gold and trend report written to {report_path}")
    return 0


def load_dollar_returns(settings: Settings) -> pd.DataFrame:
    fetcher = FrenchDataFetcher(cache_dir=settings.french_cache_dir)
    cash = fetcher.fetch_rf_monthly()
    return pd.DataFrame(
        {
            INDEX: fetcher.fetch_market_monthly(),
            GOLD: fetch_gold_fund_monthly(settings.gold_cache_dir),
            TREND: trend_fund_returns(fetch_trend_excess_monthly(settings.aqr_cache_dir), cash),
            CASH: cash,
        }
    )


def load_euro_returns(settings: Settings) -> pd.DataFrame:
    dollars_per_euro = fetch_dollars_per_euro_monthly(settings.ecb_cache_dir)
    dollars = load_dollar_returns(settings)
    cash = fetch_euro_cash_monthly(settings.ecb_cache_dir)
    return pd.DataFrame(
        {
            INDEX: in_euros(dollars[INDEX], dollars_per_euro),
            GOLD: in_euros(dollars[GOLD], dollars_per_euro),
            TREND: trend_fund_returns(fetch_trend_excess_monthly(settings.aqr_cache_dir), cash),
            CASH: cash,
        }
    )


def _render_report(dollars: LongHistory, euros: LongHistory) -> str:
    decision = decide(dollars, euros)
    lines = [
        "# A plain index with gold and trend following",
        "",
        "The protocol was fixed before the first run; see",
        "`scripts/validate_index_gold_trend.py`. The mix holds 80% US stock market, 10% gold",
        "and 10% trend following.",
        "",
        f"**Worth holding instead of the index: {yes_no(decision.is_worth_holding)}.**",
        "",
        "- **Holds up in dollars** (since 1985 at most 1 point a year behind the index and a "
        f"drawdown at least a quarter smaller): **{yes_no(decision.holds_up_in_dollars)}**",
        f"- **Holds up in euros** (the same since 1999): **{yes_no(decision.holds_up_in_euros)}**",
        "- **Goal reached** (Sharpe of the index or better with a smaller drawdown than the "
        "index and than index + cash of the same volatility, in all four tests): "
        f"**{yes_no(decision.reaches_goal)}**",
        "- **Proven** (95% interval of the Sharpe difference since 1985 above zero): "
        f"**{yes_no(decision.is_proven)}**",
        "",
        "*Mix DD* is the drawdown of the index + cash at the portfolio's volatility.",
        "Differences of Sharpe come with their 95% interval; one that contains zero may be",
        "noise. Drawdowns are measured on month-ends. The trend fund is after assumed",
        "trading costs and fees.",
        "",
        *comparison_section("In dollars, whole span", dollars, _CONTEST),
        *comparison_section("In euros, whole span", euros, _CONTEST),
    ]
    for period, bounds in SEPARATE_PERIODS.items():
        lines += comparison_section(f"In dollars, {period}", dollars.window(*bounds), _CONTEST)
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test an index with gold and trend following.")
    parser.add_argument("--output-dir", type=Path, default=Path("results/index_gold_trend"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
