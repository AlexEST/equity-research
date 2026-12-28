"""Does the 80/10/10 mix hold up with funds one can buy?

``validate_gold_and_trend.py`` tested 80% blend, 10% gold and 10% trend on
portfolios no one can buy as they are. Its owner prefers that mix to the
index for its smaller drawdown and would hold it in euros.

Protocol, fixed on 2026-12-28 before the returns of the funds were
computed or compared:

* **Two tests.** In euros, with funds sold in Europe; this one decides. In
  dollars, with their American counterparts; it reaches further back.
* **The mix**: 40% momentum fund, 40% low-volatility fund, 10% gold, 10%
  trend fund, reset monthly. The index is a fund on the S&P 500 in the
  same currency, dividends reinvested.
* **It keeps the return** if it earns at most one point a year less than
  the index.
* **It cuts the drawdown** if its largest loss, on month-ends, is at least
  a quarter smaller than the index's.
* **It holds up** if it does both.
* **The goal is reached** if the Sharpe is at least the index's, with a
  drawdown smaller than both the index's and that of the index + cash mix
  of the same volatility. This is stricter: it asks for more than holding
  less of the index.
* **It is proven** if the 95% interval of the Sharpe difference against the
  index lies above zero. Ten years can hardly show that.
* **What follows**: the mix is worth holding in euros only if it holds up
  there. No other funds and no other shares are tried.

How the funds were picked, before any comparison:

* Momentum and low volatility: the funds of iShares on US stocks, the same
  market as in the earlier studies. In euros MSCI USA Momentum (QDVA) and
  S&P 500 Minimum Volatility (MVUS), in dollars MTUM and USMV.
* Gold: Xetra-Gold (4GLD), in dollars GLD.
* Trend: Man Trend Alternative, the class for private investors, hedged to
  euros (LU0424370004); it reaches back far enough and the owner's broker
  sells it. In dollars AQR Managed Futures Strategy (AQMIX).

What was already known. The gold and trend study and its good result since
2014. MTUM and USMV were benchmarks of the project's backtests. While
looking for sources, the yearly returns of a sister class of the Man fund
for 2021-2026, the prices of AQMIX and a few values of the two iShares
funds were seen. Both trend funds are survivors of their kind.

Assumptions:

* Fund fees and the tax a fund pays on dividends are in the prices. The
  owner's commissions, spreads and taxes are not.
* The stocks and gold are not hedged: the dollar moves the euro test, the
  mix and the index alike.
* Cash is the overnight euro rate, in dollars the T-bill.
* The stock funds follow rules of their own: they hold more stocks and
  trade less often than the project's blend.

What the prices turned out to be, noted before the first run:

* The broker's prices of QDVA begin in September 2017, a year after the
  fund. The euro test therefore starts in October 2017.
* The broker has the Man fund since July 2024 only. Up to April 2025 its
  returns come from the fund's monthly report (same class, after all
  fees). Where both exist, single months differ by up to 2.7 points, as if
  the broker's months ended a day earlier; nine months together differ by
  under 1%.
* The broker has AQMIX since April 2014. The net asset values of the
  twelve months before come from Twelve Data. No distribution is on
  record after 2023; if one is missing, the fund looks worse than it was.
* The European exchanges close hours before the American ones, so the two
  tests see different month-ends.

The prices are not in git; see ``equity_research.data.factors.funds``.
MTUM, USMV and SPY are in the project's own price store.
Output: ``results/real_funds/real_funds.md``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from equity_research.backtester.results import BacktestResults
from equity_research.config import Settings, get_settings
from equity_research.data.factors.ecb import fetch_euro_cash_monthly
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.factors.funds import read_fund_returns
from equity_research.data.factors.gold import fetch_gold_fund_monthly
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging
from scripts.validate_accounting_factors import Contest, compare, comparison_section, yes_no
from scripts.validate_combined import _etf_daily_returns
from scripts.validate_gold_and_trend import (
    GOLD,
    TREND,
    WITH_BOTH,
    WITH_CASH,
    build_mixes,
)
from scripts.validate_long_history import LongHistory, monthly_returns

MOMENTUM, LOW_VOL, INDEX, CASH = "momentum", "low volatility", "index", "cash"
RETURN_GAP_ALLOWED = 0.01
DRAWDOWN_CUT_REQUIRED = 0.25
_CONTEST = Contest(deciding=WITH_BOTH, baseline=WITH_CASH)
_BLEND = "half momentum, half low volatility"

_EURO_FUNDS = {
    MOMENTUM: "QDVA",
    LOW_VOL: "MVUS",
    GOLD: "4GLD",
    TREND: "LU0424370004",
    INDEX: "SXR8",
}
_DOLLAR_STOCK_FUNDS = {MOMENTUM: "MTUM", LOW_VOL: "USMV", INDEX: "SPY"}
_DOLLAR_TREND_FUND = "AQMIX"
# MTUM opened in April 2013; the prices in the store end within May 2026.
_FIRST_DAY, _LAST_DAY = date(2013, 4, 18), date(2026, 4, 30)


@dataclass(frozen=True, slots=True)
class Decision:
    keeps_return: bool
    cuts_drawdown: bool
    reaches_goal: bool
    is_proven: bool

    @property
    def holds_up(self) -> bool:
        return self.keeps_return and self.cuts_drawdown


def build_test(returns: pd.DataFrame, index_name: str) -> LongHistory:
    """The mixes over the months in which every fund and cash has a return.

    ``returns`` has the columns ``MOMENTUM``, ``LOW_VOL``, ``GOLD``,
    ``TREND``, ``INDEX`` and ``CASH``.
    """
    complete = returns.dropna()
    stocks = LongHistory(
        portfolios=pd.DataFrame({_BLEND: complete[[MOMENTUM, LOW_VOL]].mean(axis=1)}),
        market=complete[INDEX],
        cash=complete[CASH],
        market_name=index_name,
    )
    return build_mixes(stocks, _BLEND, complete[[GOLD, TREND]])


def decide(history: LongHistory) -> Decision:
    contest = compare(history, _CONTEST.deciding, _CONTEST.baseline)
    mix, index = contest.portfolio, history.measure(history.market)
    return Decision(
        keeps_return=keeps_return(mix, index),
        cuts_drawdown=cuts_drawdown(mix, index),
        reaches_goal=contest.meets_goal,
        is_proven=contest.versus_market.ci_low > 0.0,
    )


def keeps_return(portfolio: BacktestResults, index: BacktestResults) -> bool:
    return portfolio.annualized_return >= index.annualized_return - RETURN_GAP_ALLOWED


def cuts_drawdown(portfolio: BacktestResults, index: BacktestResults) -> bool:
    return portfolio.max_drawdown >= index.max_drawdown * (1.0 - DRAWDOWN_CUT_REQUIRED)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    in_euros = build_test(load_euro_returns(settings), "S&P 500 fund in euros")
    in_dollars = build_test(load_dollar_returns(settings), "SPY")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "real_funds.md"
    report_path.write_text(_render_report(in_euros, in_dollars), encoding="utf-8")
    print(f"Real-funds report written to {report_path}")
    return 0


def load_euro_returns(settings: Settings) -> pd.DataFrame:
    funds = {
        role: read_fund_returns(settings.funds_dir, symbol) for role, symbol in _EURO_FUNDS.items()
    }
    return pd.DataFrame({**funds, CASH: fetch_euro_cash_monthly(settings.ecb_cache_dir)})


def load_dollar_returns(settings: Settings) -> pd.DataFrame:
    storage = PricesStorage(settings.parquet_dir)
    with session_scope() as session:
        daily = pd.DataFrame(
            {
                role: _etf_daily_returns(session, storage, ticker, _FIRST_DAY, _LAST_DAY)
                for role, ticker in _DOLLAR_STOCK_FUNDS.items()
            }
        )
    return pd.DataFrame(
        {
            **monthly_returns(daily),
            GOLD: fetch_gold_fund_monthly(settings.gold_cache_dir),
            TREND: read_fund_returns(settings.funds_dir, _DOLLAR_TREND_FUND),
            CASH: FrenchDataFetcher(cache_dir=settings.french_cache_dir).fetch_rf_monthly(),
        }
    )


def _render_report(in_euros: LongHistory, in_dollars: LongHistory) -> str:
    euros, dollars = decide(in_euros), decide(in_dollars)
    lines = [
        "# The 80/10/10 mix with real funds",
        "",
        "The protocol was fixed before the first run; see `scripts/validate_real_funds.py`.",
        "The test in euros decides. The mix holds 40% in a momentum fund, 40% in a",
        "low-volatility fund, 10% in gold and 10% in a trend fund.",
        "",
        f"**It holds up in euros: {yes_no(euros.holds_up)}.**",
        "",
        "| | In euros | In dollars |",
        "|---|---|---|",
        *(
            f"| {question} | {yes_no(in_euro)} | {yes_no(in_dollar)} |"
            for question, in_euro, in_dollar in (
                (
                    "Keeps the return (at most 1 point a year below the index)",
                    euros.keeps_return,
                    dollars.keeps_return,
                ),
                (
                    "Cuts the drawdown (at least a quarter smaller)",
                    euros.cuts_drawdown,
                    dollars.cuts_drawdown,
                ),
                (
                    "Goal reached (Sharpe of the index or better, smaller drawdown)",
                    euros.reaches_goal,
                    dollars.reaches_goal,
                ),
                (
                    "Proven (95% interval of the Sharpe difference above zero)",
                    euros.is_proven,
                    dollars.is_proven,
                ),
            )
        ),
        "",
        "*Mix DD* is the drawdown of the index + cash at the portfolio's volatility.",
        "Differences of Sharpe come with their 95% interval; one that contains zero may be",
        "noise. Drawdowns are measured on month-ends. Fund fees are in, the owner's",
        "commissions and taxes are not.",
        "",
        *comparison_section("Funds sold in Europe, in euros", in_euros, _CONTEST),
        *comparison_section("American funds, in dollars", in_dollars, _CONTEST),
    ]
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test the 80/10/10 mix with real funds.")
    parser.add_argument("--output-dir", type=Path, default=Path("results/real_funds"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
