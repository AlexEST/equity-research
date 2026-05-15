# Momentum 12-1 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 100%, net exposure: +100%.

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
| Total return          | +310.99% |
| Annualised return     | +13.84% |
| Annualised volatility | 27.22% |
| Sharpe ratio          | 0.52 |
| Sortino ratio         | 0.67 |
| Max drawdown          | -35.97% |
| Calmar ratio          | 0.38 |
| Total costs (USD)     | 58,312.44 |
| Avg annual turnover   | 768.99% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0008 | 0.0141 |   0.8640 | 232.0000 |
|   2015 |  0.0003 | 0.0144 |   0.3357 | 252.0000 |
|   2016 | -0.0001 | 0.0113 |  -0.1948 | 252.0000 |
|   2017 |  0.0012 | 0.0100 |   1.8485 | 251.0000 |
|   2018 |  0.0002 | 0.0183 |   0.1565 | 251.0000 |
|   2019 |  0.0011 | 0.0111 |   1.5592 | 252.0000 |
|   2020 |  0.0024 | 0.0284 |   1.3429 | 253.0000 |
|   2021 |  0.0006 | 0.0204 |   0.4479 | 252.0000 |
|   2022 | -0.0004 | 0.0190 |  -0.3753 | 251.0000 |
|   2023 |  0.0004 | 0.0127 |   0.4802 | 250.0000 |
|   2024 |  0.0010 | 0.0197 |   0.7985 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | -0.125 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.252 |
| Strategy market beta (vs SPY)           | +1.197 |
| Strategy alpha (monthly, vs SPY)        | -0.0001 |
| Alpha SE (monthly)                      | 0.0038 |
| Alpha t-stat                            | -0.03 |
| Alpha 95% CI (annualised)               | [-9.01%, +8.72%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +310.99% | -33.97% | +288.81% |
| Annualised return | +13.84% | -3.74% | +13.16% |
| Annualised vol | 27.22% | 26.61% | - |
| Sharpe ratio | 0.52 | -0.10 | - |
| Sortino ratio | 0.67 | -0.14 | - |
| Max drawdown | -35.97% | -54.77% | - |
| Calmar ratio | 0.38 | -0.07 | - |
| Avg annual turnover | 768.99% | 1624.79% | - |
| Total costs (USD) | 58,312 | 59,274 | - |
| UMD raw correlation | -0.125 | +0.636 | - |
| UMD residual correlation | +0.252 | +0.626 | - |
| Market beta vs SPY | +1.197 | -0.038 | - |
| Monthly alpha vs SPY | -0.0001 | -0.0031 | - |
| Alpha t-stat | -0.03 | -0.59 | - |

See `../momentum_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `momentum_validation.md` -- this report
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
