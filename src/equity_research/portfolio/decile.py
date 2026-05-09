"""Decile-cut portfolio constructors.

Two implementations:

* :class:`LongOnlyDecile` — equal-weight the top decile by signal.
  ``gross_exposure = 1.0``, ``net_exposure = 1.0``.
* :class:`LongShortDecile` — equal-weight long the top decile and
  short the bottom decile. ``gross_exposure = 2.0``, ``net_exposure
  = 0.0``.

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

import pandas as pd

from equity_research.logging import get_logger
from equity_research.portfolio.base import PortfolioConstructor

_log = get_logger(__name__)

DEFAULT_MIN_UNIVERSE_SIZE = 50
_DECILE_DENOMINATOR = 10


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
    """Equal-weight the top decile of the signal universe."""

    def __init__(self, *, min_universe_size: int = DEFAULT_MIN_UNIVERSE_SIZE) -> None:
        self._min_universe = min_universe_size

    @property
    def gross_exposure(self) -> float:
        return 1.0

    @property
    def net_exposure(self) -> float:
        return 1.0

    def construct(self, signal: pd.Series) -> pd.Series:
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

        top = _ranked_index(clean, ascending=False)[:decile]
        weight = 1.0 / decile
        return pd.Series(weight, index=top, dtype="float64").sort_index()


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

    def construct(self, signal: pd.Series) -> pd.Series:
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
    "LongOnlyDecile",
    "LongShortDecile",
]
