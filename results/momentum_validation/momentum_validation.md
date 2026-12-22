# Momentum 12-1 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** flat `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 100%, net exposure: +100%.

> Universe: top-1000 by market cap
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
| Total return          | +269.10% |
| Annualised return     | +12.72% |
| Annualised volatility | 24.55% |
| Sharpe ratio          | 0.55 |
| Sortino ratio         | 0.70 |
| Max drawdown          | -38.75% |
| Calmar ratio          | 0.33 |
| Total costs (USD)     | 13,643.28 |
| Avg annual turnover   | 765.31% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0004 | 0.0127 |   0.4617 | 232.0000 |
|   2015 |  0.0002 | 0.0126 |   0.2922 | 252.0000 |
|   2016 |  0.0002 | 0.0109 |   0.2473 | 252.0000 |
|   2017 |  0.0010 | 0.0093 |   1.6556 | 251.0000 |
|   2018 | -0.0002 | 0.0149 |  -0.2663 | 251.0000 |
|   2019 |  0.0011 | 0.0102 |   1.7494 | 252.0000 |
|   2020 |  0.0019 | 0.0260 |   1.1407 | 253.0000 |
|   2021 |  0.0006 | 0.0200 |   0.4528 | 252.0000 |
|   2022 | -0.0004 | 0.0182 |  -0.3101 | 251.0000 |
|   2023 |  0.0007 | 0.0120 |   0.9114 | 250.0000 |
|   2024 |  0.0011 | 0.0150 |   1.2043 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **866 / 1072 / 866 / 1052**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 1068
* 2020-02-28: 1063
* 2020-03-31: 1048
* 2020-04-30: 1055
* 2020-05-29: 1058
* 2020-06-30: 1062

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | -0.088 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.376 |
| Strategy market beta (vs SPY)           | +1.163 |
| Strategy alpha (monthly, vs SPY)        | -0.0011 |
| Alpha SE (monthly)                      | 0.0031 |
| Alpha t-stat                            | -0.35 |
| Alpha 95% CI (annualised)               | [-8.59%, +5.97%] |

The **raw** correlation is the apples-to-oranges number: a long-only momentum portfolio runs ~1.0 beta to the market, and the market itself is weakly negatively correlated with UMD over most samples, so a low or slightly negative raw correlation here is mechanical, not a bug. The **residual** correlation strips that market beta out and is the apples-to-apples factor-purity read for this variant.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +276.99%       | +12.94%             |     0.56 | -38.74%        |         9,809 |
|               10 | +269.10%       | +12.72%             |     0.55 | -38.75%        |        13,643 |
|               20 | +253.80%       | +12.29%             |     0.53 | -38.77%        |        21,020 |
|               30 | +239.13%       | +11.85%             |     0.52 | -38.80%        |        28,021 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +269.10% | +13.13% | +288.81% |
| Annualised return | +12.72% | +1.14% | +13.16% |
| Annualised vol | 24.55% | 26.01% | - |
| Sharpe ratio | 0.55 | 0.12 | - |
| Sortino ratio | 0.70 | 0.14 | - |
| Max drawdown | -38.75% | -45.65% | - |
| Calmar ratio | 0.33 | 0.02 | - |
| Avg annual turnover | 765.31% | 1581.14% | - |
| Total costs (USD) | 13,643 | 25,907 | - |
| UMD raw correlation | -0.088 | +0.906 | - |
| UMD residual correlation | +0.376 | +0.836 | - |
| Market beta vs SPY | +1.163 | -0.346 | - |
| Monthly alpha vs SPY | -0.0011 | +0.0046 | - |
| Alpha t-stat | -0.35 | +1.01 | - |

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
* Risk-free rate: Ken French `RF` (1-month T-bill, monthly), mean
  1.52% p.a. over the window
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
