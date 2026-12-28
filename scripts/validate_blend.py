"""Does the 50/50 momentum + low-vol blend with market-cap weights beat SPY?

Protocol:

* **2014-2024**, fixed in ``validate_combined.py`` before the variant's
  first run: the combined book, always invested, after tiered costs,
  judged by ``validate_timing.judge`` against SPY on the same days.
* **From 2025 on**, added on 2026-12-22 after the first period came out
  ahead of SPY (14.5% a year) and before any later return of this book
  was computed. Those years had been used for many earlier runs, so one
  good result there proves little. Same rule, same costs, same judge;
  the book simply keeps running.
* The blend passes only if it meets the goal in both periods.

The equal-weighted blend is shown next to it for comparison only. So is
the Ken French library's value-weighted half-and-half, which contains
the delisted companies ours is missing.

The year-by-year table and the returns without the best month were added
after both results were known. They describe the lead and do not enter
the verdict.

Prerequisite: ``validate_combined.py --cost-model tiered --end
2026-05-08``, once with ``--weighting equal`` and once with ``cap``,
into ``results/blend_vs_spy/equal`` and ``results/blend_vs_spy/cap``.
Output: ``results/blend_vs_spy/blend_vs_spy.md``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from equity_research.backtester.rates import MonthlyRateProvider, daily_rates
from equity_research.backtester.results import BacktestResults
from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher
from equity_research.data.ingestion.eodhd.storage import PricesStorage
from equity_research.data.storage.session import session_scope
from equity_research.logging import configure_logging
from equity_research.validation.sharpe_difference import bootstrap_sharpe_difference
from scripts.validate_combined import DAILY_RETURNS_FILE, _etf_daily_returns
from scripts.validate_long_history import LongHistory, load_long_history, monthly_returns
from scripts.validate_timing import Market, Verdict, judge, spy_mix_at_same_volatility

PERIODS = {
    "2014-2024": (None, pd.Timestamp("2024-12-31")),
    "From 2025 on": (pd.Timestamp("2025-01-01"), None),
}
_BOOTSTRAP_SEED = 20261222
COMBINED = "combined"
_LIBRARY_BLEND = "Half and half"


@dataclass(frozen=True, slots=True)
class PeriodEvaluation:
    period: str
    blend: BacktestResults
    spy: BacktestResults
    verdict: Verdict


def evaluate_blend(returns: pd.Series, market: Market) -> list[PeriodEvaluation]:
    """Judge ``returns`` against SPY on the same days, period by period."""
    evaluations = []
    for period, (start, end) in PERIODS.items():
        blend = market.measure(returns.truncate(start, end))
        spy = market.measure(market.spy.loc[blend.daily_total_returns.index])
        evaluations.append(
            PeriodEvaluation(period, blend, spy, verdict=judge(blend, spy, market.cash))
        )
    return evaluations


def passes(evaluations: list[PeriodEvaluation]) -> bool:
    return all(evaluation.verdict is not Verdict.MISSES for evaluation in evaluations)


def yearly_returns(daily: pd.Series) -> pd.Series:
    return (1.0 + daily).groupby(pd.DatetimeIndex(daily.index).year).prod() - 1.0


def best_month_against_spy(blend: pd.Series, spy: pd.Series) -> pd.Period:
    """The calendar month in which ``blend`` was furthest ahead of ``spy``."""
    daily = pd.DataFrame({"blend": blend, "spy": spy})
    by_month = (1.0 + daily).groupby(pd.DatetimeIndex(daily.index).to_period("M")).prod()
    months = pd.PeriodIndex(by_month.index)
    return months[int((by_month["blend"] - by_month["spy"]).argmax())]


def without_month(daily: pd.Series, month: pd.Period) -> pd.Series:
    return daily[pd.DatetimeIndex(daily.index).to_period("M") != month]


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    cap_weighted = load_daily_returns(args.input_dir / "cap" / DAILY_RETURNS_FILE)
    equal_weighted = load_daily_returns(args.input_dir / "equal" / DAILY_RETURNS_FILE)

    fetcher = FrenchDataFetcher(cache_dir=get_settings().french_cache_dir)
    market = load_market(pd.DatetimeIndex(cap_weighted.index), fetcher)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "blend_vs_spy.md"
    report_path.write_text(
        "\n".join(
            [
                *_verdict_lines(cap_weighted[COMBINED], equal_weighted[COMBINED], market),
                *_steadiness_lines(evaluate_blend(cap_weighted[COMBINED], market), market),
                *_library_lines(cap_weighted, load_long_history(fetcher)),
            ]
        ),
        encoding="utf-8",
    )
    print(f"Blend report written to {report_path}")
    return 0


def load_market(days: pd.DatetimeIndex, fetcher: FrenchDataFetcher) -> Market:
    """SPY and T-bills on ``days``, the days of a backtest."""
    storage = PricesStorage(get_settings().parquet_dir)
    with session_scope() as session:
        # Read from the month before, so that the first day has a return.
        month_before = (days[0] - pd.DateOffset(months=1)).date()
        spy = _etf_daily_returns(session, storage, "SPY", month_before, days[-1].date())
    rates = MonthlyRateProvider(fetcher.fetch_rf_monthly()).get_rates(
        days[0].date(), days[-1].date()
    )
    spy = spy.loc[days]
    return Market(spy=spy, cash=daily_rates(rates, spy.index))


def load_daily_returns(path: Path) -> pd.DataFrame:
    returns = pd.read_csv(path, index_col="date", parse_dates=True).astype("float64")
    if returns.isna().to_numpy().any():
        raise ValueError(f"{path} has days without a return")
    return returns


# ----- report ------------------------------------------------------------


def _verdict_lines(cap: pd.Series, equal: pd.Series, market: Market) -> list[str]:
    by_cap, by_equal = evaluate_blend(cap, market), evaluate_blend(equal, market)
    lines = [
        "# The 50/50 blend with market-cap weights against SPY",
        "",
        "Half momentum, half low volatility, top 1000 US stocks, monthly, after tiered",
        "costs. The protocol is in the docstring of `scripts/validate_blend.py`.",
        "",
        f"**Goal met in both periods: {'yes' if passes(by_cap) else 'no'}.** "
        + "; ".join(f"{e.period}: {e.verdict.value}" for e in by_cap)
        + ".",
        "",
        "- *Mix DD* is the drawdown of SPY + T-bills at the same volatility.",
        "- *Sharpe vs SPY* is the difference with its 95% interval. An interval that",
        "  contains zero means the difference may be noise.",
        "",
    ]
    for cap_weighted, equal_weighted in zip(by_cap, by_equal, strict=True):
        days = cap_weighted.blend.daily_total_returns.index
        spy = cap_weighted.spy
        lines += [
            f"## {cap_weighted.period}: {days[0].date()} to {days[-1].date()}",
            "",
            "| Portfolio | Return p.a. | Vol | Sharpe | Max DD | Mix DD | Sharpe vs SPY | Goal |",
            "|---|---|---|---|---|---|---|---|",
            f"| SPY | {metric_cells(spy)} | {spy.max_drawdown:.1%} | - | - |",
            _blend_row("**Blend, market-cap weights**", cap_weighted, market),
            _blend_row("Blend, equal weights", equal_weighted, market),
            "",
        ]
    return lines


def metric_cells(results: BacktestResults) -> str:
    return (
        f"{results.annualized_return:.2%} | {results.annualized_volatility:.1%} "
        f"| {results.sharpe_ratio:.2f} | {results.max_drawdown:.1%}"
    )


def _blend_row(name: str, evaluation: PeriodEvaluation, market: Market) -> str:
    mix = spy_mix_at_same_volatility(evaluation.blend, evaluation.spy, market.cash)
    versus = bootstrap_sharpe_difference(
        evaluation.blend.daily_excess_returns,
        evaluation.spy.daily_excess_returns,
        seed=_BOOTSTRAP_SEED,
    )
    return (
        f"| {name} | {metric_cells(evaluation.blend)} | {mix.max_drawdown:.1%} "
        f"| {versus.difference:+.2f} [{versus.ci_low:+.2f}, {versus.ci_high:+.2f}] "
        f"| {evaluation.verdict.value} |"
    )


def _steadiness_lines(evaluations: list[PeriodEvaluation], market: Market) -> list[str]:
    """Whether the lead over SPY is spread out or comes from a few good spells."""
    by_year = pd.DataFrame(
        {
            "blend": pd.concat([yearly_returns(e.blend.daily_total_returns) for e in evaluations]),
            "spy": pd.concat([yearly_returns(e.spy.daily_total_returns) for e in evaluations]),
        }
    )
    lead = by_year["blend"] - by_year["spy"]
    lines = [
        "## How steady is the lead?",
        "",
        "Added after the results were known; not part of the verdict.",
        f"The blend was ahead of SPY in {int((lead > 0).sum())} of {len(lead)} calendar years "
        "(the first and the last are incomplete).",
        "",
        "| Year | Blend | SPY | Lead |",
        "|---|---|---|---|",
        *(
            f"| {year} | {row.blend:.1%} | {row.spy:.1%} | {row.blend - row.spy:+.1%} |"
            for year, row in by_year.iterrows()
        ),
        "",
    ]
    for evaluation in evaluations:
        blend, spy = evaluation.blend.daily_total_returns, evaluation.spy.daily_total_returns
        best = best_month_against_spy(blend, spy)
        blend_rest = market.measure(without_month(blend, best))
        spy_rest = market.measure(without_month(spy, best))
        lines.append(
            f"- {evaluation.period} without its best month against SPY ({best}): "
            f"{blend_rest.annualized_return:.2%} a year, SPY {spy_rest.annualized_return:.2%}."
        )
    return [*lines, ""]


def _library_lines(cap_weighted: pd.DataFrame, history: LongHistory) -> list[str]:
    """Our blend next to the library's, which still holds the delisted companies."""
    ours = monthly_returns(cap_weighted)[COMBINED]
    # The last month is cut short by the price data; the library's is whole.
    ours = ours.iloc[:-1]
    rows = []
    for period, (start, end) in PERIODS.items():
        blend = ours.truncate(start, end)
        library = history.portfolios.loc[blend.index, _LIBRARY_BLEND]
        by_name = {
            "US market": history.market.loc[blend.index],
            "Library blend, delisted companies included": library,
            "Our blend, market-cap weights": blend,
        }
        for name, returns in by_name.items():
            measured = history.measure(returns)
            rows.append(f"| {period} | {name} | {metric_cells(measured)} |")
    correlation = ours.corr(history.portfolios.loc[ours.index, _LIBRARY_BLEND])
    return [
        "## How much of it is survivorship?",
        "",
        "Our stock data only hold companies that still trade today. The Ken French",
        "library's version of the same blend holds the ones that disappeared too. Whole",
        f"months, both after costs; their correlation is {correlation:.2f}. Where the",
        "library's blend is not ahead of the market, our lead is not to be trusted.",
        "",
        "| Period | Portfolio | Return p.a. | Vol | Sharpe | Max DD, month-ends |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
    ]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Judge the cap-weighted blend against SPY.")
    parser.add_argument("--input-dir", type=Path, default=Path("results/blend_vs_spy"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/blend_vs_spy"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
