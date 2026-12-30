"""What a private holder of a few funds keeps after order costs and tax.

The holder pays in once, brings the funds back to their shares in fixed
months and sells everything at the end. Months in between change nothing,
so the shares drift.

Tax is a flat rate on realised gains, taken when a fund is sold. Funds are
sold at their average purchase price, order costs lower the gain, and a loss
is set against later gains without limit. A loss left at the end is worth
nothing. Real tax law differs from country to country in every one of these
points; the model shows the size of the effect, not a tax bill.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import pandas as pd

EVERY_MONTH = frozenset(range(1, 13))
_MONTHS_PER_YEAR = 12
_SHARES_TOLERANCE = 1e-9


@dataclass(frozen=True, slots=True)
class OrderCost:
    """A commission with a minimum, and half the gap between bid and ask."""

    minimum_eur: float
    share_of_order: float
    half_spread: float

    def on(self, order_eur: float) -> float:
        commission = max(self.minimum_eur, self.share_of_order * order_eur)
        return commission + self.half_spread * order_eur


@dataclass(frozen=True, slots=True)
class AccountTerms:
    paid_in_eur: float
    tax_rate: float
    order_costs: Mapping[str, OrderCost]
    rebalance_months: frozenset[int]
    smallest_order_eur: float


@dataclass(frozen=True, slots=True)
class AccountHistory:
    """``worth_eur`` starts with the money paid in, before the first purchase."""

    worth_eur: pd.Series
    after_sale_eur: float
    order_costs_eur: float
    taxes_eur: float

    @property
    def annual_return(self) -> float:
        """Return a year on the money paid in, once everything is sold and taxed."""
        years = (len(self.worth_eur) - 1) / _MONTHS_PER_YEAR
        return float((self.after_sale_eur / self.worth_eur.iloc[0]) ** (1.0 / years) - 1.0)

    @property
    def max_drawdown(self) -> float:
        return float((self.worth_eur / self.worth_eur.cummax() - 1.0).min())


@dataclass(slots=True)
class _Position:
    worth_eur: float = 0.0
    paid_eur: float = 0.0


@dataclass(slots=True)
class _Account:
    terms: AccountTerms
    positions: dict[str, _Position]
    unused_losses_eur: float = 0.0
    order_costs_eur: float = 0.0
    taxes_eur: float = 0.0

    @property
    def worth_eur(self) -> float:
        return sum(position.worth_eur for position in self.positions.values())

    def buy(self, amounts_eur: Mapping[str, float]) -> None:
        for fund, amount_eur in amounts_eur.items():
            position = self.positions[fund]
            position.worth_eur += amount_eur - self._pay_order(fund, amount_eur)
            position.paid_eur += amount_eur

    def sell(self, amounts_eur: Mapping[str, float]) -> float:
        """The money left after order costs and tax."""
        received_eur = gain_eur = 0.0
        for fund, amount_eur in amounts_eur.items():
            position = self.positions[fund]
            paid_eur = position.paid_eur * amount_eur / position.worth_eur
            net_eur = amount_eur - self._pay_order(fund, amount_eur)
            position.worth_eur -= amount_eur
            position.paid_eur -= paid_eur
            received_eur += net_eur
            gain_eur += net_eur - paid_eur
        return received_eur - self._pay_tax(gain_eur)

    def rebalance(self, shares: Mapping[str, float]) -> None:
        total_eur = self.worth_eur
        surplus_eur = {
            fund: position.worth_eur - shares[fund] * total_eur
            for fund, position in self.positions.items()
        }
        smallest_eur = self.terms.smallest_order_eur
        sales = {fund: eur for fund, eur in surplus_eur.items() if eur > smallest_eur}
        gaps = {fund: -eur for fund, eur in surplus_eur.items() if -eur > smallest_eur}
        if not sales or not gaps:
            return
        to_invest_eur = self.sell(sales)
        self.buy({fund: to_invest_eur * eur / sum(gaps.values()) for fund, eur in gaps.items()})

    def _pay_order(self, fund: str, order_eur: float) -> float:
        cost_eur = self.terms.order_costs[fund].on(order_eur)
        self.order_costs_eur += cost_eur
        return cost_eur

    def _pay_tax(self, gain_eur: float) -> float:
        balance_eur = gain_eur - self.unused_losses_eur
        self.unused_losses_eur = max(0.0, -balance_eur)
        tax_eur = self.terms.tax_rate * max(0.0, balance_eur)
        self.taxes_eur += tax_eur
        return tax_eur


def simulate_account(
    returns: pd.DataFrame, shares: Mapping[str, float], terms: AccountTerms
) -> AccountHistory:
    """Hold ``shares`` of the columns of ``returns``, monthly and at month-ends."""
    held = returns[list(shares)]
    if held.isna().to_numpy().any():
        raise ValueError("Returns are missing for some months")
    if abs(sum(shares.values()) - 1.0) > _SHARES_TOLERANCE:
        raise ValueError(f"Shares must add up to 1, got {sum(shares.values())}")

    account = _Account(terms, {fund: _Position() for fund in shares})
    account.buy({fund: share * terms.paid_in_eur for fund, share in shares.items()})
    months = pd.DatetimeIndex(held.index)
    worth_eur = [terms.paid_in_eur]
    for month, month_returns in zip(months, held.to_numpy(), strict=True):
        for position, month_return in zip(account.positions.values(), month_returns, strict=True):
            position.worth_eur *= 1.0 + float(month_return)
        if month.month in terms.rebalance_months and month != months[-1]:
            account.rebalance(shares)
        worth_eur.append(account.worth_eur)

    after_sale_eur = account.sell({f: p.worth_eur for f, p in account.positions.items()})
    return AccountHistory(
        worth_eur=pd.Series(worth_eur, months.insert(0, months[0] - pd.offsets.MonthEnd(1))),
        after_sale_eur=after_sale_eur,
        order_costs_eur=account.order_costs_eur,
        taxes_eur=account.taxes_eur,
    )
