"""What is left of the index with gold and trend after costs and tax?

``validate_index_gold_trend.py`` found that 80% index, 10% gold, 10% trend
met both of its bars in euros, but reset the shares every month for free.
Its owner still considers holding the mix, in euros. This study asks what
order costs and tax leave of it if the shares are reset once a year.

Protocol, fixed on 2026-12-30 before any return after costs or any result
of a yearly reset was computed:

* **The mix that decides** is reset once a year, at the end of December.
  Money is paid in once, in January 1999, and everything is sold in May 2026.
* **Six cases**: 30,000 and 100,000 euros, each with 0%, 20% and 30% tax on
  realised gains. The owner's tax is not known, so the mix has to pass in
  all six.
* **It holds up** if in every case it earns at most one point a year less
  than the index and its drawdown is at least a quarter smaller. These are
  the bars of ``validate_real_funds.py``. The index is bought once and sold
  at the end, on the same terms.
* **It beats cash** if in every case it earns more and falls less than 80%
  index, 20% cash, reset on the same days and on the same terms. Holding less
  of the index is the simpler way to a smaller drawdown.
* **What follows**: the mix is worth holding in euros after costs only if it
  does both. The verdict of ``validate_index_gold_trend.py``, a near miss in
  dollars, stays as it is. No other shares and no other costs are tried.

Shown as description, without a say: the mix reset every month; the same
yearly reset at the end of each other month, since December is one draw out
of twelve; the case without any cost; and the funds of
``validate_real_funds.py`` since October 2017.

What was already known. Without costs and reset monthly, the mix returned
9.08% a year with a drawdown of -41.5%, the index 8.94% and -58.2%, the index
with cash 7.63% and -46.3%. So the first bar can only be missed if costs
and tax take more than a point a year. With the real funds since 2017 the mix
returned 13.80% with -14.5%, the index fund 14.89% with -17.6%: already more
than a point behind before any cost, and less than a quarter smaller.

Terms:

* Commissions are those of Interactive Brokers: 0.05% of an order and at
  least 3 euros on Xetra, 4.95 euros for a trend fund that is not listed.
  Half the gap between bid and ask is put at 0.05%. The issuer of Xetra-Gold
  names 0.1% as its average gap; for a fund on the S&P 500 this is on the
  high side.
* The broker asks for at least 3,000 dollars in the first order of an
  unlisted fund. At a share of 10% this takes about 30,000 euros, hence the
  smaller amount. Later orders below 100 euros are not sent.
* Tax and its limits are those of ``equity_research.backtester.
  investor_account``. An account that defers all tax until money is taken
  out lies between 0% and the owner's rate.
* Cash is a money-market fund bought and taxed like the index fund.
* Returns are those of ``validate_index_gold_trend.py``: the index is free of
  fees, gold and the trend fund are after theirs.
* Drawdowns are measured on month-ends, on the worth of the account before
  the final sale.

Added after the first run, as description only: without the momentum fund the
prices of the real funds reach back to January 2015, so that longer span is
shown next to the one announced above.

Output: ``results/index_mix_costs/index_mix_costs.md``.
"""

from __future__ import annotations

import argparse
import calendar
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from equity_research.backtester.investor_account import (
    EVERY_MONTH,
    AccountHistory,
    AccountTerms,
    OrderCost,
    simulate_account,
)
from equity_research.config import get_settings
from equity_research.logging import configure_logging
from scripts.validate_accounting_factors import yes_no
from scripts.validate_gold_and_trend import GOLD, TREND
from scripts.validate_index_gold_trend import CASH, INDEX, MIXES, WITH_BOTH, WITH_CASH
from scripts.validate_index_gold_trend import load_euro_returns as load_long_returns
from scripts.validate_real_funds import DRAWDOWN_CUT_REQUIRED, RETURN_GAP_ALLOWED
from scripts.validate_real_funds import load_euro_returns as load_fund_returns

AMOUNTS_EUR = (30_000.0, 100_000.0)
TAX_RATES = (0.0, 0.20, 0.30)
_DECEMBER = 12
_FUNDS_ANNOUNCED_FROM = "2017-10-01"
_SMALLEST_ORDER_EUR = 100.0
_LISTED_FUND = OrderCost(minimum_eur=3.0, share_of_order=0.0005, half_spread=0.0005)
_UNLISTED_FUND = OrderCost(minimum_eur=4.95, share_of_order=0.0, half_spread=0.0)
_FREE = OrderCost(minimum_eur=0.0, share_of_order=0.0, half_spread=0.0)
_ORDER_COSTS = {
    INDEX: _LISTED_FUND,
    GOLD: _LISTED_FUND,
    CASH: _LISTED_FUND,
    TREND: _UNLISTED_FUND,
}


@dataclass(frozen=True, slots=True)
class Case:
    """The same money on the same terms in the index and in two mixes."""

    index: AccountHistory
    with_cash: AccountHistory
    mix: AccountHistory

    @property
    def holds_up(self) -> bool:
        return (
            self.mix.annual_return >= self.index.annual_return - RETURN_GAP_ALLOWED
            and self.mix.max_drawdown >= self.index.max_drawdown * (1.0 - DRAWDOWN_CUT_REQUIRED)
        )

    @property
    def beats_cash(self) -> bool:
        return (
            self.mix.annual_return > self.with_cash.annual_return
            and self.mix.max_drawdown > self.with_cash.max_drawdown
        )


@dataclass(frozen=True, slots=True)
class Decision:
    holds_up: bool
    beats_cash: bool

    @property
    def is_worth_holding(self) -> bool:
        return self.holds_up and self.beats_cash


def decide(cases: Sequence[Case]) -> Decision:
    return Decision(
        holds_up=all(case.holds_up for case in cases),
        beats_cash=all(case.beats_cash for case in cases),
    )


def holder_terms(amount_eur: float, tax_rate: float, reset_month: int = _DECEMBER) -> AccountTerms:
    return AccountTerms(
        paid_in_eur=amount_eur,
        tax_rate=tax_rate,
        order_costs=_ORDER_COSTS,
        rebalance_months=frozenset({reset_month}),
        smallest_order_eur=_SMALLEST_ORDER_EUR,
    )


def free_terms(rebalance_months: frozenset[int]) -> AccountTerms:
    return AccountTerms(
        paid_in_eur=AMOUNTS_EUR[0],
        tax_rate=0.0,
        order_costs=dict.fromkeys(_ORDER_COSTS, _FREE),
        rebalance_months=rebalance_months,
        smallest_order_eur=0.0,
    )


def run_case(returns: pd.DataFrame, terms: AccountTerms) -> Case:
    """``returns`` has the columns ``INDEX``, ``GOLD``, ``TREND`` and ``CASH``."""
    return Case(
        index=simulate_account(returns, {INDEX: 1.0}, terms),
        with_cash=simulate_account(returns, MIXES[WITH_CASH], terms),
        mix=simulate_account(returns, MIXES[WITH_BOTH], terms),
    )


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    long_returns = load_long_returns(settings).dropna()
    fund_returns = load_fund_returns(settings)[[INDEX, GOLD, TREND, CASH]].dropna()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "index_mix_costs.md"
    report_path.write_text(_render_report(long_returns, fund_returns), encoding="utf-8")
    print(f"Index-mix cost report written to {report_path}")
    return 0


def _render_report(long_returns: pd.DataFrame, fund_returns: pd.DataFrame) -> str:
    cases = [
        run_case(long_returns, holder_terms(amount_eur, tax_rate))
        for amount_eur in AMOUNTS_EUR
        for tax_rate in TAX_RATES
    ]
    decision = decide(cases)
    lines = [
        "# The index with gold and trend after costs and tax",
        "",
        "The protocol was fixed before the first run; see",
        "`scripts/validate_index_mix_costs.py`. The mix holds 80% US stock market, 10% gold",
        "and 10% trend following, in euros, and is reset once a year, in December.",
        "",
        f"**Worth holding in euros after costs and tax: {yes_no(decision.is_worth_holding)}.**",
        "",
        "- **Holds up** (at most 1 point a year behind the index and a drawdown at least a "
        f"quarter smaller, in all six cases): **{yes_no(decision.holds_up)}**",
        "- **Beats cash** (earns more and falls less than 80% index, 20% cash, in all six "
        f"cases): **{yes_no(decision.beats_cash)}**",
        "",
        "Each cell is the return a year after the final sale and the largest drawdown.",
        "Drawdowns are measured on month-ends. Tax is a flat rate on realised gains; real",
        "tax law differs from country to country.",
        "",
        *_cases_section("Since 1999, the test that decides", long_returns),
        *_burden_section(long_returns),
        *_reset_month_section(long_returns),
        *_cases_section(
            "Real funds, shown only", fund_returns.truncate(before=_FUNDS_ANNOUNCED_FROM)
        ),
        *_cases_section("Real funds as far back as their prices go, shown only", fund_returns),
    ]
    return "\n".join(lines)


def _cases_section(title: str, returns: pd.DataFrame) -> list[str]:
    rows = [("No costs, no tax", free_terms(frozenset({_DECEMBER})), free_terms(EVERY_MONTH))]
    for amount_eur in AMOUNTS_EUR:
        for tax_rate in TAX_RATES:
            yearly = holder_terms(amount_eur, tax_rate)
            monthly = replace(yearly, rebalance_months=EVERY_MONTH)
            rows.append((_case_name(amount_eur, tax_rate), yearly, monthly))
    lines = [
        f"## {title}: {_span(returns)}",
        "",
        "| Case | Index | 80% index, 20% cash | **Mix, reset yearly** | Mix, reset monthly |",
        "|---|---|---|---|---|",
    ]
    for name, yearly, monthly in rows:
        case = run_case(returns, yearly)
        mix_monthly = simulate_account(returns, MIXES[WITH_BOTH], monthly)
        accounts = (case.index, case.with_cash, case.mix, mix_monthly)
        lines.append(f"| {name} | " + " | ".join(map(_figures, accounts)) + " |")
    return [*lines, ""]


def _burden_section(returns: pd.DataFrame) -> list[str]:
    lines = [
        "## What the mix pays",
        "",
        "Euros over the whole span, the final sale included; for the index in brackets.",
        "",
        "| Case | Order costs | Tax | Left after the sale |",
        "|---|---|---|---|",
    ]
    for amount_eur in AMOUNTS_EUR:
        for tax_rate in TAX_RATES:
            case = run_case(returns, holder_terms(amount_eur, tax_rate))
            mix, index = case.mix, case.index
            lines.append(
                f"| {_case_name(amount_eur, tax_rate)} "
                f"| {mix.order_costs_eur:,.0f} ({index.order_costs_eur:,.0f}) "
                f"| {mix.taxes_eur:,.0f} ({index.taxes_eur:,.0f}) "
                f"| {mix.after_sale_eur:,.0f} ({index.after_sale_eur:,.0f}) |"
            )
    return [*lines, ""]


def _reset_month_section(returns: pd.DataFrame) -> list[str]:
    amount_eur, tax_rate = AMOUNTS_EUR[0], TAX_RATES[-1]
    lines = [
        f"## The month of the yearly reset: {_case_name(amount_eur, tax_rate)}",
        "",
        "| Reset at the end of | Mix | Holds up | Beats cash |",
        "|---|---|---|---|",
    ]
    for month in sorted(EVERY_MONTH):
        case = run_case(returns, holder_terms(amount_eur, tax_rate, reset_month=month))
        lines.append(
            f"| {calendar.month_name[month]} | {_figures(case.mix)} "
            f"| {yes_no(case.holds_up)} | {yes_no(case.beats_cash)} |"
        )
    return [*lines, ""]


def _case_name(amount_eur: float, tax_rate: float) -> str:
    return f"{amount_eur:,.0f} euros, {tax_rate:.0%} tax"


def _figures(account: AccountHistory) -> str:
    return f"{account.annual_return:.2%} / {account.max_drawdown:.1%}"


def _span(returns: pd.DataFrame) -> str:
    return f"{returns.index[0]:%Y-%m} to {returns.index[-1]:%Y-%m}"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Test the index mix after costs and tax.")
    parser.add_argument("--output-dir", type=Path, default=Path("results/index_mix_costs"))
    return parser


if __name__ == "__main__":
    sys.exit(main())
