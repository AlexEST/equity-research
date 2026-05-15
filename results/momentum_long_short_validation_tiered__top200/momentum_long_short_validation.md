# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 200%, net exposure: +0%.

> Universe: top-200 by market cap
> with 10% buffer band. Hard filters:
> price >= $5,
> ADV60 >= $5,000,000,
> mcap >= $1,000,000,000,
> listing_days >= 252,
> common stock on NYSE / NASDAQ / AMEX.
> Market cap = EDGAR shares_outstanding x raw close at t-1.

## Headline metrics (net of costs)

| Metric                | Value |
| --------------------- | ----- |
| Total return          | -33.97% |
| Annualised return     | -3.74% |
| Annualised volatility | 26.61% |
| Sharpe ratio          | -0.10 |
| Sortino ratio         | -0.14 |
| Max drawdown          | -54.77% |
| Calmar ratio          | -0.07 |
| Total costs (USD)     | 59,274.18 |
| Avg annual turnover   | 1624.79% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0001 | 0.0107 |  -0.1398 | 232.0000 |
|   2015 |  0.0006 | 0.0134 |   0.7307 | 252.0000 |
|   2016 | -0.0012 | 0.0132 |  -1.3909 | 252.0000 |
|   2017 |  0.0004 | 0.0109 |   0.5408 | 251.0000 |
|   2018 |  0.0006 | 0.0130 |   0.7583 | 251.0000 |
|   2019 | -0.0006 | 0.0111 |  -0.8954 | 252.0000 |
|   2020 |  0.0016 | 0.0289 |   0.8742 | 253.0000 |
|   2021 | -0.0005 | 0.0205 |  -0.3601 | 252.0000 |
|   2022 |  0.0005 | 0.0202 |   0.3660 | 251.0000 |
|   2023 | -0.0014 | 0.0136 |  -1.5926 | 250.0000 |
|   2024 | -0.0001 | 0.0186 |  -0.0762 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **200 / 216 / 200 / 209**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 208
* 2020-02-28: 212
* 2020-03-31: 208
* 2020-04-30: 208
* 2020-05-29: 207
* 2020-06-30: 210

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.636 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.626 |
| Strategy market beta (vs SPY)           | -0.038 |
| Strategy alpha (monthly, vs SPY)        | -0.0031 |
| Alpha SE (monthly)                      | 0.0052 |
| Alpha t-stat                            | -0.59 |
| Alpha 95% CI (annualised)               | [-15.97%, +8.57%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | -33.97% | +310.99% | +288.81% |
| Annualised return | -3.74% | +13.84% | +13.16% |
| Annualised vol | 26.61% | 27.22% | - |
| Sharpe ratio | -0.10 | 0.52 | - |
| Sortino ratio | -0.14 | 0.67 | - |
| Max drawdown | -54.77% | -35.97% | - |
| Calmar ratio | -0.07 | 0.38 | - |
| Avg annual turnover | 1624.79% | 768.99% | - |
| Total costs (USD) | 59,274 | 58,312 | - |
| UMD raw correlation | +0.636 | -0.125 | - |
| UMD residual correlation | +0.626 | +0.252 | - |
| Market beta vs SPY | -0.038 | +1.197 | - |
| Monthly alpha vs SPY | -0.0031 | -0.0001 | - |
| Alpha t-stat | -0.59 | -0.03 | - |

See `../momentum_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `momentum_long_short_validation.md` -- this report
* `equity_vs_spy.png` -- strategy gross + net + SPY
* `drawdown.png` -- strategy net drawdown
* `universe_size.png` -- universe member count at each rebalance
* `universe_sizes.csv` -- raw rebalance-date -> count series

## Backfill provenance

* Universe loader: EODHD `/exchange-symbol-list/US` (active + delisted)
* Prices: EODHD `/eod`, `/splits`, `/div` per ticker (vendor
  adjusted_close persisted; self-recompute deferred to Phase 2)
* Risk-free rate: flat 2.50% (FRED not configured
  in this run)
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
