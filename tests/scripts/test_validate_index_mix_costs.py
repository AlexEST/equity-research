"""Terms and verdict of ``scripts/validate_index_mix_costs.py`` on made-up numbers."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from scripts.validate_gold_and_trend import GOLD, TREND
from scripts.validate_index_gold_trend import CASH, INDEX, WITH_BOTH, build_test
from scripts.validate_index_mix_costs import (
    AMOUNTS_EUR,
    Case,
    Decision,
    decide,
    free_terms,
    holder_terms,
    run_case,
)

from equity_research.backtester.investor_account import EVERY_MONTH, AccountHistory

_MONTHS = pd.date_range("1999-02-28", "2004-01-31", freq="ME", name="date")


def _account(annual_return: float, max_drawdown: float) -> AccountHistory:
    """One year that starts at 100, falls by the drawdown and ends at the return."""
    end = 100.0 * (1.0 + annual_return)
    worth = [100.0, 100.0 * (1.0 + max_drawdown), *np.linspace(end, end, 11)]
    return AccountHistory(pd.Series(worth), after_sale_eur=end, order_costs_eur=0, taxes_eur=0)


def _case(mix: AccountHistory) -> Case:
    return Case(index=_account(0.08, -0.60), with_cash=_account(0.065, -0.47), mix=mix)


_PASSES = _case(_account(0.075, -0.44))


@pytest.mark.parametrize(
    ("cases", "expected"),
    [
        pytest.param([_PASSES, _PASSES], Decision(True, True), id="passes everywhere"),
        pytest.param(
            [_PASSES, _case(_account(0.069, -0.44))],
            Decision(False, True),
            id="more than a point behind in one case",
        ),
        pytest.param(
            [_case(_account(0.075, -0.46)), _PASSES],
            Decision(False, True),
            id="drawdown less than a quarter smaller in one case",
        ),
        pytest.param(
            [_PASSES, Case(_account(0.07, -0.60), _account(0.065, -0.47), _account(0.064, -0.44))],
            Decision(True, False),
            id="earns less than with cash in one case",
        ),
        pytest.param(
            [_PASSES, Case(_account(0.08, -0.60), _account(0.065, -0.43), _account(0.075, -0.44))],
            Decision(True, False),
            id="falls more than with cash in one case",
        ),
    ],
)
def test_every_case_has_to_pass(cases: list[Case], expected: Decision) -> None:
    decision = decide(cases)

    assert decision == expected
    assert decision.is_worth_holding == (expected.holds_up and expected.beats_cash)


def _made_up_returns() -> pd.DataFrame:
    rng = np.random.default_rng(3)
    return pd.DataFrame(
        {
            INDEX: rng.normal(0.010, 0.045, len(_MONTHS)),
            GOLD: rng.normal(0.006, 0.045, len(_MONTHS)),
            TREND: rng.normal(0.005, 0.035, len(_MONTHS)),
            CASH: 0.002,
        },
        index=_MONTHS,
    )


def test_free_monthly_resets_repeat_the_study_without_costs() -> None:
    returns = _made_up_returns()

    mix = run_case(returns, free_terms(EVERY_MONTH)).mix

    expected = (1.0 + build_test(returns, "index").portfolios[WITH_BOTH]).cumprod()
    assert (mix.worth_eur.iloc[1:] / mix.worth_eur.iloc[0]).to_numpy() == pytest.approx(
        expected.to_numpy()
    )


def test_the_index_is_bought_once_and_the_mix_first_reset_in_december() -> None:
    returns = _made_up_returns() * 0.0
    returns[INDEX] = 0.02
    yearly = holder_terms(AMOUNTS_EUR[0], tax_rate=0.0)

    case = run_case(returns, yearly)
    never_reset = run_case(returns, replace(yearly, rebalance_months=frozenset()))

    # 30,000 euros bought and 98,000 sold, each at 0.05% commission and 0.05% spread.
    assert case.index.order_costs_eur == pytest.approx(30.0 + 98.0, abs=1.0)
    paid_for_reset = never_reset.mix.worth_eur - case.mix.worth_eur
    first_december = paid_for_reset.index.get_loc(pd.Timestamp("1999-12-31"))
    assert int((paid_for_reset > 0.0).to_numpy().argmax()) == first_december


def test_tax_and_costs_never_help() -> None:
    returns = _made_up_returns()
    amount_eur = AMOUNTS_EUR[0]

    kept = [
        run_case(returns, terms).mix.after_sale_eur
        for terms in (
            free_terms(frozenset({12})),
            holder_terms(amount_eur, tax_rate=0.0),
            holder_terms(amount_eur, tax_rate=0.2),
            holder_terms(amount_eur, tax_rate=0.3),
        )
    ]

    assert kept == sorted(kept, reverse=True)
    assert len(set(kept)) == len(kept)
