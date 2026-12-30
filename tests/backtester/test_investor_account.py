"""A private holder's account on returns simple enough to work out by hand."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd
import pytest

from equity_research.backtester.investor_account import (
    EVERY_MONTH,
    AccountTerms,
    OrderCost,
    simulate_account,
)

_FREE = OrderCost(minimum_eur=0.0, share_of_order=0.0, half_spread=0.0)
_HALVES = {"a": 0.5, "b": 0.5}
_DECEMBER = frozenset({12})


def _terms(
    *,
    tax_rate: float = 0.0,
    order_costs: Mapping[str, OrderCost] | None = None,
    rebalance_months: frozenset[int] = _DECEMBER,
    smallest_order_eur: float = 0.0,
) -> AccountTerms:
    return AccountTerms(
        paid_in_eur=1000.0,
        tax_rate=tax_rate,
        order_costs=order_costs or {"a": _FREE, "b": _FREE},
        rebalance_months=rebalance_months,
        smallest_order_eur=smallest_order_eur,
    )


def _returns(a: list[float], b: list[float], first_month: str = "2020-12") -> pd.DataFrame:
    months = pd.date_range(first_month, periods=len(a), freq="ME", name="date")
    return pd.DataFrame({"a": a, "b": b}, index=months)


@pytest.mark.parametrize(
    ("order_eur", "expected_cost"),
    [
        pytest.param(1000.0, 3.0 + 0.5, id="the minimum applies"),
        pytest.param(6000.0, 3.0 + 3.0, id="the minimum equals the share"),
        pytest.param(20000.0, 10.0 + 10.0, id="the share applies"),
    ],
)
def test_order_cost_is_commission_plus_half_the_spread(
    order_eur: float, expected_cost: float
) -> None:
    cost = OrderCost(minimum_eur=3.0, share_of_order=0.0005, half_spread=0.0005)

    assert cost.on(order_eur) == pytest.approx(expected_cost)


def test_free_monthly_rebalancing_earns_the_weighted_return_of_each_month() -> None:
    rng = np.random.default_rng(7)
    returns = _returns(list(rng.normal(0.01, 0.05, 40)), list(rng.normal(0.0, 0.03, 40)))

    account = simulate_account(returns, _HALVES, _terms(rebalance_months=EVERY_MONTH))

    expected = 1000.0 * (1.0 + returns.mean(axis=1)).cumprod()
    assert account.worth_eur.iloc[1:].to_numpy() == pytest.approx(expected.to_numpy())
    assert account.after_sale_eur == pytest.approx(expected.iloc[-1])


def test_nothing_is_traded_outside_the_rebalancing_months() -> None:
    returns = _returns([1.0, 1.0, 0.0], [0.0, 0.0, 0.0], first_month="2020-01")

    account = simulate_account(returns, _HALVES, _terms())

    assert account.worth_eur.to_list() == pytest.approx([1000.0, 1500.0, 2500.0, 2500.0])


def test_rebalancing_pays_tax_on_the_part_of_the_gain_it_sells() -> None:
    returns = _returns([1.0, 0.0], [0.0, 0.0])

    account = simulate_account(returns, _HALVES, _terms(tax_rate=0.25))

    # 1000 in "a" cost 500. Selling 250 of it realises 125, of which 31.25 is tax.
    assert account.worth_eur.to_list() == pytest.approx([1000.0, 1468.75, 1468.75])
    # The rest of "a" is worth 750 and cost 375; "b" was bought at today's price.
    assert account.taxes_eur == pytest.approx(31.25 + 0.25 * 375.0)
    assert account.after_sale_eur == pytest.approx(1468.75 - 0.25 * 375.0)


def test_an_earlier_loss_is_set_against_later_gains_once() -> None:
    returns = _returns([-0.5, 1.0, 0.0], [-0.1, 0.0, 0.0])

    account = simulate_account(returns, _HALVES, _terms(tax_rate=0.5, rebalance_months=EVERY_MONTH))

    # Month 1: 250 and 450. Selling 100 of "b", which cost 111.11, loses 11.11.
    # Month 2: 700 and 350. Selling 175 of "a", which cost 150, gains 25.
    # End: "a" gains 75, "b" loses 38.89, and no earlier loss is left.
    assert account.taxes_eur == pytest.approx(0.5 * (25.0 - 11.11) + 0.5 * (75.0 - 38.89), abs=0.01)


def test_order_costs_leave_the_account_at_the_start_the_rebalancing_and_the_end() -> None:
    ten_euros = OrderCost(minimum_eur=10.0, share_of_order=0.0, half_spread=0.0)
    returns = _returns([1.0, 0.0], [0.0, 0.0])

    account = simulate_account(
        returns, _HALVES, _terms(order_costs={"a": ten_euros, "b": ten_euros})
    )

    # Six orders: two purchases, a sale and a purchase in December, two final sales.
    assert account.order_costs_eur == pytest.approx(60.0)
    assert account.worth_eur.to_list() == pytest.approx([1000.0, 1450.0, 1450.0])
    assert account.after_sale_eur == pytest.approx(1430.0)


def test_orders_below_the_smallest_size_are_not_sent() -> None:
    returns = _returns([0.1, 0.0], [0.0, 0.0])

    # "a" is 25 euros above its half.
    sent = simulate_account(returns, _HALVES, _terms(tax_rate=0.5, smallest_order_eur=24.0))
    not_sent = simulate_account(returns, _HALVES, _terms(tax_rate=0.5, smallest_order_eur=26.0))

    assert sent.worth_eur.iloc[1] < 1050.0
    assert not_sent.worth_eur.iloc[1] == pytest.approx(1050.0)


@pytest.mark.parametrize(
    "c_return", [pytest.param(0.35, id="a little over"), pytest.param(0.30, id="a little under")]
)
def test_a_fund_close_to_its_share_is_left_alone(c_return: float) -> None:
    ten_euros = OrderCost(minimum_eur=10.0, share_of_order=0.0, half_spread=0.0)
    returns = _returns([0.5, 0.0], [0.0, 0.0]).assign(c=[c_return, 0.0])
    terms = _terms(order_costs=dict.fromkeys("abc", ten_euros), smallest_order_eur=10.0)

    account = simulate_account(returns, {"a": 0.5, "b": 0.3, "c": 0.2}, terms)

    # In December "a" is far over and "c" less than 10 euros off: one sale, one purchase.
    assert account.order_costs_eur == pytest.approx(3 * 10.0 + 2 * 10.0 + 3 * 10.0)


def test_yearly_return_is_what_the_holder_keeps_and_the_drawdown_what_the_account_shows() -> None:
    returns = _returns([0.0] * 11 + [-0.2, 0.5] + [0.0] * 11, [0.0] * 24, "2020-01")

    account = simulate_account(returns, {"a": 1.0}, _terms(tax_rate=0.5))

    assert account.after_sale_eur == pytest.approx(1100.0)
    assert account.annual_return == pytest.approx(1.1**0.5 - 1.0)
    assert account.max_drawdown == pytest.approx(-0.2)


def test_missing_returns_are_refused() -> None:
    with pytest.raises(ValueError, match="missing"):
        simulate_account(_returns([0.1, float("nan")], [0.0, 0.0]), _HALVES, _terms())


def test_shares_must_add_up_to_the_whole_account() -> None:
    with pytest.raises(ValueError, match="add up"):
        simulate_account(_returns([0.1], [0.0]), {"a": 0.5, "b": 0.4}, _terms())
