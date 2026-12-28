"""What does it save to sell later, and is it worth it?

Protocol, fixed on 2026-12-28 before the rule was run on any real price:

* **Rule**: a stock is bought when it enters the top 10% of the signal and
  sold when it leaves the top 20%. So far it was sold as soon as it left
  the top 10%. The pair 10%/20% is the one Novy-Marx and Velikov (2016)
  use for signals that trade this much, momentum and idiosyncratic
  volatility among them. No other pair is tried.
* **Everything else stays**: the 50/50 blend of ``validate_combined.py``,
  top 1000, monthly, tiered costs, 2014-01-31 to 2026-05-08, once with
  market-cap and once with equal weights.
* **Worth doing** if the Sharpe after costs over the whole span is higher
  with the rule in both blends. Both, because the reason for the rule,
  lower costs, holds for both; a gain in one alone would come from which
  stocks it happened to keep.
* **Proven** if the 95% interval of the difference lies above zero in both.
* **Keeps the goal** if the blend with market-cap weights, the only one to
  meet the goal of ``validate_blend.py`` in both periods, still does.
* **What follows**: if it is worth doing, the blend is to be run with the
  rule. Otherwise the blend stays as it is and the idea is closed.
* **What was already known**: in the paper, on US stocks up to 2013, the
  rule costs a little return and saves more in trading. For the
  equal-weighted blend the gain was guessed, not computed, at 0.3 to 0.4
  points a year. Many earlier runs used these years, none with this rule.

The net gain is split in two. *Costs saved* is the change of the gap
between the returns before and after costs. *Return before costs* is what
the later sales did to the choice of stocks; over a dozen years much of it
is luck.

Added after the first run, as description only: how much of the costs is
commission.

Limits: the account starts at 100,000 dollars, so the minimum commission
per trade matters more than in a large one. Prices are loaded only for
companies that still trade. The rule keeps falling stocks longer, and
those that later went under are missing, so it may look a little better
than it is.

Prerequisite: ``validate_combined.py --cost-model tiered --end
2026-05-08`` with ``--weighting equal`` and ``cap``: without the rule into
``results/blend_vs_spy/{equal,cap}``, with ``--hold-deciles 2`` into
``results/holding_buffer/{equal,cap}``.
Output: ``results/holding_buffer/holding_buffer.md``.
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
from scripts.validate_accounting_factors import yes_no
from scripts.validate_blend import (
    COMBINED,
    PERIODS,
    evaluate_blend,
    load_daily_returns,
    load_market,
    metric_cells,
    passes,
)
from scripts.validate_combined import DAILY_RETURNS_FILE, GROSS_RETURNS_FILE, TRADING_FILE
from scripts.validate_timing import Market, judge

_BLENDS = {"cap": "Market-cap weights", "equal": "Equal weights"}
_SLEEVES = {"momentum": "Momentum", "low_vol": "Low volatility"}
_WHOLE_SPAN = "Whole span"
_AT_ONCE, _BUFFERED = "Sold at once", "Held to the top 20%"
_BOOTSTRAP_SEED = 20261228
_REBALANCES_PER_YEAR = 12


@dataclass(frozen=True, slots=True)
class BlendRun:
    """What ``validate_combined.py`` wrote down about one run."""

    net: pd.DataFrame
    gross: pd.DataFrame
    trading: pd.DataFrame

    def window(self, start: pd.Timestamp | None, end: pd.Timestamp | None) -> BlendRun:
        return BlendRun(
            net=self.net.truncate(start, end),
            gross=self.gross.truncate(start, end),
            trading=self.trading.truncate(start, end),
        )


@dataclass(frozen=True, slots=True)
class Book:
    """Returns after costs, and what the costs took from them."""

    net: BacktestResults
    costs_per_year: float


@dataclass(frozen=True, slots=True)
class RuleEffect:
    """The same blend sold at once and with the buffer, on the same days."""

    at_once: Book
    buffered: Book
    sharpe: SharpeDifference

    @property
    def costs_saved(self) -> float:
        return self.at_once.costs_per_year - self.buffered.costs_per_year

    @property
    def net_gain(self) -> float:
        return self.buffered.net.annualized_return - self.at_once.net.annualized_return

    @property
    def gain_before_costs(self) -> float:
        return self.net_gain - self.costs_saved


@dataclass(frozen=True, slots=True)
class Decision:
    is_worth_doing: bool
    is_proven: bool
    keeps_goal: bool


def measure_book(run: BlendRun, column: str, market: Market) -> Book:
    net, gross = market.measure(run.net[column]), market.measure(run.gross[column])
    return Book(net=net, costs_per_year=gross.annualized_return - net.annualized_return)


def measure_effect(at_once: BlendRun, buffered: BlendRun, market: Market) -> RuleEffect:
    before, after = (measure_book(run, COMBINED, market) for run in (at_once, buffered))
    return RuleEffect(
        at_once=before,
        buffered=after,
        sharpe=bootstrap_sharpe_difference(
            after.net.daily_excess_returns, before.net.daily_excess_returns, seed=_BOOTSTRAP_SEED
        ),
    )


def decide(at_once: dict[str, BlendRun], buffered: dict[str, BlendRun], market: Market) -> Decision:
    """Both arguments hold one run for each of the weightings in ``_BLENDS``."""
    effects = [measure_effect(at_once[key], buffered[key], market) for key in _BLENDS]
    return Decision(
        is_worth_doing=all(effect.sharpe.difference > 0.0 for effect in effects),
        is_proven=all(effect.sharpe.ci_low > 0.0 for effect in effects),
        keeps_goal=passes(evaluate_blend(buffered["cap"].net[COMBINED], market)),
    )


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    at_once = {key: _load_run(args.at_once_dir / key) for key in _BLENDS}
    buffered = {key: _load_run(args.buffered_dir / key) for key in _BLENDS}
    market = load_market(
        pd.DatetimeIndex(at_once["cap"].net.index),
        FrenchDataFetcher(cache_dir=get_settings().french_cache_dir),
    )

    report_path = args.buffered_dir / "holding_buffer.md"
    report_path.write_text("\n".join(_render(at_once, buffered, market)), encoding="utf-8")
    print(f"Holding-buffer report written to {report_path}")
    return 0


def _load_run(directory: Path) -> BlendRun:
    return BlendRun(
        net=load_daily_returns(directory / DAILY_RETURNS_FILE),
        gross=load_daily_returns(directory / GROSS_RETURNS_FILE),
        trading=load_daily_returns(directory / TRADING_FILE),
    )


# ----- report ------------------------------------------------------------


def _render(
    at_once: dict[str, BlendRun], buffered: dict[str, BlendRun], market: Market
) -> list[str]:
    decision = decide(at_once, buffered, market)
    lines = [
        "# Selling later: hold a stock to the top 20% of the signal",
        "",
        "Half momentum, half low volatility, top 1000 US stocks, monthly, after tiered",
        "costs. The protocol was fixed before the first run; see the docstring of",
        "`scripts/validate_holding_buffer.py`.",
        "",
        f"- **Worth doing** (higher Sharpe in both blends over the whole span): "
        f"**{yes_no(decision.is_worth_doing)}**",
        f"- **Proven** (95% interval above zero in both): **{yes_no(decision.is_proven)}**",
        f"- **Keeps the goal** (market-cap weights against SPY, both periods): "
        f"**{yes_no(decision.keeps_goal)}**",
        "",
        "Net gain = costs saved + change of the return before costs. The second part comes",
        "from which stocks the rule kept, and much of it is luck.",
        "",
    ]
    for key, title in _BLENDS.items():
        lines += _blend_section(title, at_once[key], buffered[key], market)
    return [*lines, *_sleeve_section(at_once, buffered, market)]


def _blend_section(title: str, at_once: BlendRun, buffered: BlendRun, market: Market) -> list[str]:
    results, effects = [], []
    for period, (start, end) in {_WHOLE_SPAN: (None, None), **PERIODS}.items():
        effect = measure_effect(at_once.window(start, end), buffered.window(start, end), market)
        spy = market.measure(market.spy.loc[effect.at_once.net.daily_total_returns.index])
        results.append(f"| {period} | SPY | {metric_cells(spy)} | - | - |")
        for rule, book in ((_AT_ONCE, effect.at_once), (_BUFFERED, effect.buffered)):
            verdict = judge(book.net, spy, market.cash)
            results.append(
                f"| {period} | {rule} | {metric_cells(book.net)} | {book.costs_per_year:.2%} "
                f"| {verdict.value} |"
            )
        versus = effect.sharpe
        effects.append(
            f"| {period} | {effect.costs_saved:+.2%} | {effect.gain_before_costs:+.2%} "
            f"| {effect.net_gain:+.2%} "
            f"| {versus.difference:+.3f} [{versus.ci_low:+.3f}, {versus.ci_high:+.3f}] |"
        )
    return [
        f"## {title}",
        "",
        "| Period | Portfolio | Return p.a. | Vol | Sharpe | Max DD | Costs p.a. | Goal |",
        "|---|---|---|---|---|---|---|---|",
        *results,
        "",
        "| Period | Costs saved | Return before costs | Net gain | Sharpe difference |",
        "|---|---|---|---|---|",
        *effects,
        "",
    ]


def _sleeve_section(
    at_once: dict[str, BlendRun], buffered: dict[str, BlendRun], market: Market
) -> list[str]:
    rows = []
    for key, title in _BLENDS.items():
        for sleeve, sleeve_title in _SLEEVES.items():
            for rule, run in ((_AT_ONCE, at_once[key]), (_BUFFERED, buffered[key])):
                book = measure_book(run, sleeve, market)
                turnover = run.trading[f"{sleeve}_turnover"].mean() * _REBALANCES_PER_YEAR
                commission = run.trading[f"{sleeve}_commission"].mean() * _REBALANCES_PER_YEAR
                rows.append(
                    f"| {title} | {sleeve_title} | {rule} | {turnover:.0%} "
                    f"| {run.trading[f'{sleeve}_names'].mean():.0f} | {book.costs_per_year:.2%} "
                    f"| {commission:.2%} "
                    f"| {book.net.annualized_return:.2%} | {book.net.sharpe_ratio:.2f} |"
                )
    return [
        "## The two halves over the whole span",
        "",
        "Turnover counts buys and sells: swapping the whole book once is 200%. The",
        "commission is a part of the costs; its column was added after the first run.",
        "",
        "| Blend | Half | Rule | Turnover p.a. | Names | Costs p.a. | Commission p.a. "
        "| Return p.a. | Sharpe |",
        "|---|---|---|---|---|---|---|---|---|",
        *rows,
        "",
    ]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Judge selling later against selling at once.")
    parser.add_argument("--at-once-dir", type=Path, default=Path("results/blend_vs_spy"))
    parser.add_argument("--buffered-dir", type=Path, default=Path("results/holding_buffer"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
