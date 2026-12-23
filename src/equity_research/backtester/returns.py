"""Daily portfolio-return aggregation with weight drift (step 5c-iii-A).

One holding period (between two consecutive rebalances) is the unit of
work. ``compute_holding_period`` takes the target weights set on the
rebalance date plus the price path through the period, and returns:

* ``portfolio_returns`` — one float per trading day (the first day's
  return is 0 by convention since no overnight price change has been
  realised yet).
* ``weights_history`` — drifted weights at each day's close. Weights
  drift between rebalances per the standard formula
  ``w_i[t] = w_i[t-1] * (1 + r_i[t]) / (1 + r_p[t])``.

Architectural notes (per user spec 2026-05-09):

* **Total returns**: ``prices`` here is expected to be the
  ``adjusted_close`` column from the parquet store; splits and
  dividends are already baked in.
* **Simple returns** (not log) for portfolio aggregation, so weights
  combine linearly via dot product.
* **Daily compounding** within the holding period; the (still
  pending) engine layer stitches periods together with
  ``cumprod(1 + portfolio_return)``.

Corporate-action handling **inside** the period:

* Splits / dividends: invisible — already in adjusted_close.
* Missing bars: a gap between two observed prices is bridged, so the
  move across the gap lands on the day the security trades again.
* Delistings: a security that drops out of ``prices`` mid-period
  contributes 0 to subsequent returns and keeps its weight, i.e. it
  is carried at its last observed price until the next rebalance
  (last-price recovery, not zero recovery).
* Mergers (cash / stock): no corporate-action handler exists in the
  engine, so a merged-away security looks like a delisting here
  (carried at its last price, sold at the next rebalance).
"""

from __future__ import annotations

import pandas as pd

from equity_research.logging import get_logger

_log = get_logger(__name__)


def compute_holding_period(
    initial_weights: pd.Series,
    prices: pd.DataFrame,
    *,
    cash_rate_daily: pd.Series | None = None,
) -> tuple[pd.Series, pd.DataFrame]:
    """Compute daily portfolio returns and drifted weights.

    ``initial_weights`` is a Series indexed by ``security_id`` with
    the target weights set at the rebalance close (day 0 of the
    period).

    ``prices`` is a DataFrame indexed by ``date`` (ascending) with
    columns ``security_id``. The first row is the rebalance close;
    subsequent rows are the close on each subsequent trading day.

    ``cash_rate_daily`` is the per-day rate earned by the capital not
    held in stocks, ``1 - sum(weights)``: zero for a fully invested
    long-only book, the whole NAV for a dollar-neutral long-short
    (its collateral). It must cover every date in ``prices.index``.
    Omitted, cash earns nothing. Short-borrow fees are charged by the
    cost model, not here.

    Returns ``(portfolio_returns, weights_history)``:

    * ``portfolio_returns`` — Series indexed like ``prices.index``,
      ``portfolio_returns.iloc[0] == 0.0`` (no overnight return yet).
    * ``weights_history`` — DataFrame indexed like ``prices.index``
      with one column per ``security_id`` from ``initial_weights``;
      the first row equals ``initial_weights`` (after reindexing).
    """
    if prices.empty:
        return (
            pd.Series(dtype="float64", name="portfolio_return"),
            pd.DataFrame(dtype="float64"),
        )
    if not prices.index.is_monotonic_increasing:
        raise ValueError("prices.index must be sorted ascending")

    # Reindex weights onto the price columns; missing securities are
    # treated as zero-weight (they're outside our universe today).
    cols = prices.columns
    weights_now = initial_weights.reindex(cols, fill_value=0.0).astype("float64")

    # Forward-fill so a missing bar between two prices does not swallow
    # the move across it (pandas >= 3 pct_change no longer pads). After
    # the last observed price the fill yields a flat price, i.e. 0 return.
    stock_returns = prices.ffill().pct_change().fillna(0.0)
    cash_returns = _cash_returns_on(prices.index, cash_rate_daily)

    portfolio_returns: list[float] = []
    weights_history: list[pd.Series] = []

    for i, _date in enumerate(prices.index):
        if i == 0:
            portfolio_returns.append(0.0)
            weights_history.append(weights_now.copy())
            continue

        ret_today = stock_returns.iloc[i]
        cash_weight = 1.0 - float(weights_now.sum())
        port_ret = float((weights_now * ret_today).sum()) + cash_weight * float(
            cash_returns.iloc[i]
        )
        portfolio_returns.append(port_ret)

        denominator = 1.0 + port_ret
        if denominator == 0.0:
            # Pathological case: portfolio return of -100% (full
            # loss). All subsequent returns are zero on a portfolio
            # with no value left.
            _log.warning(
                "returns.full_loss",
                day_index=i,
                portfolio_return=port_ret,
            )
            weights_now = pd.Series(0.0, index=cols, dtype="float64")
        else:
            weights_now = weights_now * (1.0 + ret_today) / denominator

        weights_history.append(weights_now.copy())

    portfolio_series = pd.Series(
        portfolio_returns,
        index=prices.index,
        name="portfolio_return",
        dtype="float64",
    )
    history = pd.DataFrame(weights_history, index=prices.index)
    history.columns.name = "security_id"
    return portfolio_series, history


def _cash_returns_on(index: pd.Index, cash_rate_daily: pd.Series | None) -> pd.Series:
    if cash_rate_daily is None:
        return pd.Series(0.0, index=index, dtype="float64")
    aligned = cash_rate_daily.reindex(index)
    if aligned.isna().any():
        raise ValueError("cash_rate_daily must cover every date in prices.index")
    return aligned.astype("float64")


def stitch_period_returns(periods: list[pd.Series]) -> pd.Series:
    """Concatenate per-period portfolio-return Series into one timeline.

    The first day of each period (after period 0) is the rebalance
    close, which by convention carries a zero return (the new
    weights have not had time to move yet). To avoid double-counting,
    we drop the first row of every period after the first.
    """
    if not periods:
        return pd.Series(dtype="float64", name="portfolio_return")
    head = periods[0]
    tail = [p.iloc[1:] for p in periods[1:] if not p.empty]
    return pd.concat([head, *tail])


__all__ = ["compute_holding_period", "stitch_period_returns"]
