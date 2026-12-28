"""Portfolio constructor interface.

A constructor is a pure function ``signal, date, held names -> weights``
plus two self-describing exposure properties the backtester reads to size
capital deployment:

* ``gross_exposure`` — sum of absolute weights at full deployment
  (1.0 for long-only, 2.0 for a balanced long-short).
* ``net_exposure`` — sum of signed weights at full deployment
  (1.0 for long-only, 0.0 for a balanced long-short).

Implementations declare these as constants on the class because they
are part of the contract, not a runtime computation: a constructor
that decides "actually I'm 1.7 gross today" would defeat the point
of letting the backtester pre-allocate margin.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Collection
from datetime import date

import pandas as pd


class PortfolioConstructor(ABC):
    """Map a per-security signal to a per-security target weight.

    Concrete subclasses must:

    * implement :meth:`construct` (pure function signal, date, held
      names -> weights).
    * expose :attr:`gross_exposure` and :attr:`net_exposure` as
      constants describing the constructor's full-deployment shape.

    Returned weight Series have ``security_id`` as the index and
    ``float64`` dtype. Securities not in the result are implicitly
    weighted zero.
    """

    @property
    @abstractmethod
    def gross_exposure(self) -> float:
        """Sum of absolute weights at full deployment."""

    @property
    @abstractmethod
    def net_exposure(self) -> float:
        """Sum of signed weights at full deployment."""

    @abstractmethod
    def construct(
        self, signal: pd.Series, *, as_of: date, held: Collection[int] = ()
    ) -> pd.Series:
        """Turn a signal Series into a target-weight Series.

        ``as_of`` is the rebalance date, for rules that weigh by
        something other than the signal; only what was known before it
        may be used.

        ``held`` are the names in the book just before the rebalance,
        for rules that would rather keep a name than trade it.

        ``signal`` is a ``pd.Series`` indexed by ``security_id`` with
        float scores (higher = more attractive). NaN entries are
        treated as missing and dropped before ranking.

        Returns an empty Series (with float64 dtype) when the
        post-NaN universe is too small to construct a portfolio with
        the configured rule.
        """


__all__ = ["PortfolioConstructor"]
