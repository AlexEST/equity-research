"""Does profitability help a momentum portfolio in Europe and Japan?

``validate_accounting_factors.py`` left a lead: in the US, momentum, low
volatility and profitability in equal parts kept the market's Sharpe with
a smaller drawdown in every period. It did not count, because another
portfolio had been named to decide. Two other markets can test the lead
on returns that did not suggest it.

Protocol, fixed on 2026-12-28 before any return of these files was seen:

* **Data**: Ken French library, Europe and Japan, monthly in US dollars
  since November 1990. The library has no low-volatility portfolios there,
  so the question is narrower: does profitability help momentum? Both
  portfolios are the best fifth of the region's biggest stocks (the top
  size group of five), value-weighted.
* **Two portfolios are compared**: half momentum, half profitability
  against half momentum, half index. Mixing momentum with almost anything
  steadies it, so momentum alone would be too easy to beat. The index in
  the other half shows what profitability itself adds.
* **The lead is confirmed** if the half with profitability has the higher
  Sharpe in all three of: Europe from 2014 on, Japan from 2014 on, and the
  two regions held half and half over the whole history.
* **It is proven** only if the 95% interval of that last difference lies
  above zero.
* **The goal is reached** if momentum with profitability has a Sharpe at
  least the regional market's, with a drawdown smaller than both the
  market's and that of the market + T-bill mix of the same volatility, in
  both regions, before 2014 and from 2014 on.
* **What follows**: a profitability signal is built on the project's own
  data only if the lead is confirmed. Otherwise the idea is closed.
* **What was already known**: Fama and French (2017) report, on data up to
  2015, that profitability paid in Europe and hardly at all in Japan;
  that momentum has been weak in Japan is published too. This is why the
  years from 2014 on decide by region and the whole history only for both
  together.

Costs are those of ``validate_accounting_factors.py``: 1.39% a year for
momentum, 0.58% for profitability, nothing for the index and for resetting
the halves. Trading abroad usually costs more. Drawdowns are measured on
month-ends. The files are built on Bloomberg data and do not say how they
treat delisted companies.

Output: ``results/profitability_abroad/profitability_abroad.md``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from equity_research.config import get_settings
from equity_research.data.factors.french import FrenchDataFetcher, Region
from equity_research.logging import configure_logging
from scripts.validate_accounting_factors import (
    ACCOUNTING_COST_PER_YEAR,
    PROFITABILITY,
    Comparison,
    Contest,
    compare,
    comparison_section,
    yes_no,
)
from scripts.validate_long_history import (
    MOMENTUM,
    MOMENTUM_COST_PER_YEAR,
    MONTHS_PER_YEAR,
    LongHistory,
)

WITH_PROFITABILITY = "Half momentum, half profitability"
WITH_INDEX = "Half momentum, half index"
_CONTEST = Contest(deciding=WITH_PROFITABILITY, baseline=WITH_INDEX)

_BEFORE_2014 = (None, "2013-12-31")
_SINCE_2014 = ("2014-01-01", None)


@dataclass(frozen=True, slots=True)
class Decision:
    is_confirmed: bool
    is_proven: bool
    reaches_goal: bool


def build_region(
    region: Region,
    momentum: pd.Series,
    profitability: pd.Series,
    market: pd.Series,
    cash: pd.Series,
) -> LongHistory:
    """The region's portfolios after costs, over the months all series have."""
    returns = pd.DataFrame(
        {
            MOMENTUM: momentum - MOMENTUM_COST_PER_YEAR / MONTHS_PER_YEAR,
            PROFITABILITY: profitability - ACCOUNTING_COST_PER_YEAR / MONTHS_PER_YEAR,
            "market": market,
            "cash": cash,
        }
    ).dropna()
    portfolios = returns[[MOMENTUM, PROFITABILITY]].assign(
        **{
            WITH_PROFITABILITY: returns[[MOMENTUM, PROFITABILITY]].mean(axis=1),
            WITH_INDEX: returns[[MOMENTUM, "market"]].mean(axis=1),
        }
    )
    return LongHistory(
        portfolios=portfolios,
        market=returns["market"],
        cash=returns["cash"],
        market_name=f"{region} market",
    )


def hold_both(europe: LongHistory, japan: LongHistory) -> LongHistory:
    """Half of the money in each region, reset monthly."""
    return LongHistory(
        portfolios=(europe.portfolios + japan.portfolios) / 2.0,
        market=(europe.market + japan.market) / 2.0,
        cash=europe.cash,
        market_name="Both markets",
    )


def decide(europe: LongHistory, japan: LongHistory) -> Decision:
    regions = (europe, japan)
    recent = [_contest(region.window(*_SINCE_2014)).versus_baseline for region in regions]
    both = _contest(hold_both(europe, japan)).versus_baseline
    return Decision(
        is_confirmed=all(versus.difference > 0.0 for versus in (*recent, both)),
        is_proven=both.ci_low > 0.0,
        reaches_goal=all(
            _contest(region.window(*period)).meets_goal
            for region in regions
            for period in (_BEFORE_2014, _SINCE_2014)
        ),
    )


def _contest(history: LongHistory) -> Comparison:
    return compare(history, _CONTEST.deciding, _CONTEST.baseline)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    fetcher = FrenchDataFetcher(cache_dir=get_settings().french_cache_dir)
    europe, japan = (load_region(fetcher, region) for region in (Region.EUROPE, Region.JAPAN))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "profitability_abroad.md"
    report_path.write_text(_render_report(europe, japan), encoding="utf-8")
    print(f"Profitability-abroad report written to {report_path}")
    return 0


def load_region(fetcher: FrenchDataFetcher, region: Region) -> LongHistory:
    return build_region(
        region,
        momentum=fetcher.fetch_regional_momentum_monthly(region),
        profitability=fetcher.fetch_regional_profitability_monthly(region),
        market=fetcher.fetch_regional_market_monthly(region),
        cash=fetcher.fetch_rf_monthly(),
    )


def _render_report(europe: LongHistory, japan: LongHistory) -> str:
    decision = decide(europe, japan)
    lines = [
        "# Profitability next to momentum in Europe and Japan",
        "",
        "Big stocks from the Ken French library, in US dollars, after costs. The protocol",
        "was fixed before the first run; see `scripts/validate_profitability_abroad.py`.",
        "",
        "- **Lead confirmed** (higher Sharpe with profitability than with the index in the "
        "other half: Europe from 2014 on, Japan from 2014 on, both over the whole history): "
        f"**{yes_no(decision.is_confirmed)}**",
        "- **Proven** (95% interval for both over the whole history above zero): "
        f"**{yes_no(decision.is_proven)}**",
        "- **Goal reached** (Sharpe of the market or better with a smaller drawdown, both "
        f"regions, before and from 2014 on): **{yes_no(decision.reaches_goal)}**",
        "",
        "*Mix DD* is the drawdown of the market + T-bills at the portfolio's volatility.",
        "Differences of Sharpe come with their 95% interval; one that contains zero may be",
        "noise. Drawdowns are measured on month-ends.",
        "",
    ]
    for name, history in (("Europe", europe), ("Japan", japan)):
        lines += comparison_section(f"{name}, from 2014 on", history.window(*_SINCE_2014), _CONTEST)
        lines += comparison_section(f"{name}, before 2014", history.window(*_BEFORE_2014), _CONTEST)
    lines += comparison_section(
        "Europe and Japan, half each, whole history", hold_both(europe, japan), _CONTEST
    )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Test profitability next to momentum in Europe and Japan."
    )
    parser.add_argument("--output-dir", type=Path, default=Path("results/profitability_abroad"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
