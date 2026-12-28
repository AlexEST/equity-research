"""Decile-cut portfolio constructors.

Three implementations:

* :class:`LongOnlyDecile` — equal-weight the top decile by signal.
  ``gross_exposure = 1.0``, ``net_exposure = 1.0``.
* :class:`CapWeightedLongOnlyDecile` — the same picks, weighted by
  market cap. Same exposures.
* :class:`LongShortDecile` — equal-weight long the top decile and
  short the bottom decile. ``gross_exposure = 2.0``, ``net_exposure
  = 0.0``.

The long-only constructors can hold on to what they own: a name is
bought when it enters the top decile and sold when it leaves the top
``hold_deciles`` deciles. At the default of 1 the two ranges are the same.
A wider hold range trades less and holds more names than one decile
(Novy-Marx and Velikov 2016, "buy/hold spread").

Decile size is ``len(clean_universe) // 10``. The constructors return
an empty Series when the post-NaN universe is below
``DEFAULT_MIN_UNIVERSE_SIZE`` (50): a smaller universe gives a single
sub-five-name leg whose t-statistic is too noisy to be useful, and
collapsing to "no trade" is the right behaviour. A WARNING is logged
on each empty return.

Tie-breaking is deterministic: securities with identical signal
values are ordered by ``security_id`` ascending, so a re-run on the
same inputs produces the same picks.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date
from typing import override

import pandas as pd

from equity_research.logging import get_logger
from equity_research.portfolio.base import PortfolioConstructor

_log = get_logger(__name__)

DEFAULT_MIN_UNIVERSE_SIZE = 50
_DECILE_DENOMINATOR = 10

MarketCaps = Callable[[date, Sequence[int]], Mapping[int, float]]


def _decile_size(n: int) -> int:
    return n // _DECILE_DENOMINATOR


def _ranked_index(signal: pd.Series, *, ascending: bool) -> pd.Index:
    """Return ``signal.index`` ordered by signal then security_id.

    Stable sort + the secondary tie-break key make tie-handling
    reproducible across runs and pandas versions.
    """
    df = signal.rename("signal").reset_index()
    id_col = df.columns[0]
    df = df.sort_values(["signal", id_col], ascending=[ascending, True], kind="stable")
    return pd.Index(df[id_col].to_numpy())


class LongOnlyDecile(PortfolioConstructor):
    """Equal-weight the top decile of the signal universe, and the held
    names that are still in its top ``hold_deciles`` deciles."""

    def __init__(
        self,
        *,
        min_universe_size: int = DEFAULT_MIN_UNIVERSE_SIZE,
        hold_deciles: int = 1,
    ) -> None:
        if not 1 <= hold_deciles <= _DECILE_DENOMINATOR:
            raise ValueError(f"hold_deciles must be 1 to {_DECILE_DENOMINATOR}, got {hold_deciles}")
        self._min_universe = min_universe_size
        self._hold_deciles = hold_deciles

    @property
    def gross_exposure(self) -> float:
        return 1.0

    @property
    def net_exposure(self) -> float:
        return 1.0

    @override
    def construct(
        self, signal: pd.Series, *, as_of: date, held: Collection[int] = ()
    ) -> pd.Series:
        clean = signal.dropna()
        n = len(clean)
        decile = _decile_size(n)
        if n < self._min_universe or decile == 0:
            _log.warning(
                "portfolio.empty",
                constructor="LongOnlyDecile",
                universe_size=n,
                min_required=self._min_universe,
            )
            return pd.Series(dtype="float64")

        ranked = _ranked_index(clean, ascending=False)
        hold_range = ranked[: decile * self._hold_deciles]
        picks = ranked[:decile].union(hold_range[hold_range.isin(list(held))])
        return pd.Series(1.0 / len(picks), index=picks, dtype="float64").sort_index()


class CapWeightedLongOnlyDecile(PortfolioConstructor):
    """The picks of :class:`LongOnlyDecile`, weighted by market cap.

    ``market_caps`` gives the whole issuer's cap for each of its share
    classes, so it is divided by the number of classes in the universe:
    GOOG and GOOGL together weigh what Alphabet is worth.
    """

    def __init__(
        self,
        *,
        market_caps: MarketCaps,
        issuer_by_id: Mapping[int, str],
        min_universe_size: int = DEFAULT_MIN_UNIVERSE_SIZE,
        hold_deciles: int = 1,
    ) -> None:
        self._market_caps = market_caps
        self._issuer_by_id = issuer_by_id
        self._picks = LongOnlyDecile(min_universe_size=min_universe_size, hold_deciles=hold_deciles)

    @property
    def gross_exposure(self) -> float:
        return self._picks.gross_exposure

    @property
    def net_exposure(self) -> float:
        return self._picks.net_exposure

    @override
    def construct(
        self, signal: pd.Series, *, as_of: date, held: Collection[int] = ()
    ) -> pd.Series:
        picks = self._picks.construct(signal, as_of=as_of, held=held).index
        if picks.empty:
            return pd.Series(dtype="float64")

        caps = pd.Series(self._market_caps(as_of, picks.tolist()), dtype="float64").reindex(picks)
        if caps.isna().any():
            raise ValueError(f"no market cap on {as_of} for {picks[caps.isna()].tolist()}")

        issuers = signal.dropna().index.map(self._issuer_by_id)
        classes_per_issuer = issuers.value_counts()
        own_caps = caps / picks.map(self._issuer_by_id).map(classes_per_issuer)
        return (own_caps / own_caps.sum()).sort_index()


class LongShortDecile(PortfolioConstructor):
    """Equal-weight long the top decile and short the bottom decile."""

    def __init__(self, *, min_universe_size: int = DEFAULT_MIN_UNIVERSE_SIZE) -> None:
        self._min_universe = min_universe_size

    @property
    def gross_exposure(self) -> float:
        return 2.0

    @property
    def net_exposure(self) -> float:
        return 0.0

    @override
    def construct(
        self, signal: pd.Series, *, as_of: date, held: Collection[int] = ()
    ) -> pd.Series:
        clean = signal.dropna()
        n = len(clean)
        decile = _decile_size(n)
        if n < self._min_universe or decile == 0:
            _log.warning(
                "portfolio.empty",
                constructor="LongShortDecile",
                universe_size=n,
                min_required=self._min_universe,
            )
            return pd.Series(dtype="float64")

        ranked_desc = _ranked_index(clean, ascending=False)
        # nsmallest needs the opposite secondary key so ties go to the
        # *lowest* security_id consistently regardless of side.
        ranked_asc = _ranked_index(clean, ascending=True)
        top = ranked_desc[:decile]
        bottom = ranked_asc[:decile]
        long_w = 1.0 / decile
        short_w = -1.0 / decile
        long_part = pd.Series(long_w, index=top, dtype="float64")
        short_part = pd.Series(short_w, index=bottom, dtype="float64")
        return pd.concat([long_part, short_part]).sort_index()


__all__ = [
    "DEFAULT_MIN_UNIVERSE_SIZE",
    "CapWeightedLongOnlyDecile",
    "LongOnlyDecile",
    "LongShortDecile",
]
