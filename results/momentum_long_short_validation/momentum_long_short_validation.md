# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** flat `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

Gross exposure: 200%, net exposure: +0%.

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
| Total return          | +13.13% |
| Annualised return     | +1.14% |
| Annualised volatility | 26.01% |
| Sharpe ratio          | 0.12 |
| Sortino ratio         | 0.14 |
| Max drawdown          | -45.65% |
| Calmar ratio          | 0.02 |
| Total costs (USD)     | 25,907.40 |
| Avg annual turnover   | 1581.14% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0005 | 0.0079 |  -1.0219 | 232.0000 |
|   2015 |  0.0009 | 0.0129 |   1.1195 | 252.0000 |
|   2016 | -0.0013 | 0.0135 |  -1.5465 | 252.0000 |
|   2017 |  0.0001 | 0.0090 |   0.2090 | 251.0000 |
|   2018 |  0.0001 | 0.0091 |   0.1042 | 251.0000 |
|   2019 | -0.0001 | 0.0116 |  -0.1178 | 252.0000 |
|   2020 |  0.0011 | 0.0319 |   0.5244 | 253.0000 |
|   2021 | -0.0004 | 0.0190 |  -0.3016 | 252.0000 |
|   2022 |  0.0018 | 0.0223 |   1.2506 | 251.0000 |
|   2023 | -0.0007 | 0.0143 |  -0.8239 | 250.0000 |
|   2024 |  0.0010 | 0.0119 |   1.3935 | 252.0000 |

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
| Raw Pearson(strategy, UMD)              | +0.906 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.836 |
| Strategy market beta (vs SPY)           | -0.346 |
| Strategy alpha (monthly, vs SPY)        | +0.0046 |
| Alpha SE (monthly)                      | 0.0046 |
| Alpha t-stat                            | +1.01 |
| Alpha 95% CI (annualised)               | [-5.24%, +16.30%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +18.43%        | +1.56%              |     0.13 | -44.56%        |        22,372 |
|               10 | +13.13%        | +1.14%              |     0.12 | -45.65%        |        25,907 |
|               20 | +3.19%         | +0.29%              |     0.08 | -47.77%        |        32,499 |
|               30 | -5.90%         | -0.56%              |     0.05 | -49.80%        |        38,497 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +13.13% | +269.10% | +288.81% |
| Annualised return | +1.14% | +12.72% | +13.16% |
| Annualised vol | 26.01% | 24.55% | - |
| Sharpe ratio | 0.12 | 0.55 | - |
| Sortino ratio | 0.14 | 0.70 | - |
| Max drawdown | -45.65% | -38.75% | - |
| Calmar ratio | 0.02 | 0.33 | - |
| Avg annual turnover | 1581.14% | 765.31% | - |
| Total costs (USD) | 25,907 | 13,643 | - |
| UMD raw correlation | +0.906 | -0.088 | - |
| UMD residual correlation | +0.836 | +0.376 | - |
| Market beta vs SPY | -0.346 | +1.163 | - |
| Monthly alpha vs SPY | +0.0046 | -0.0011 | - |
| Alpha t-stat | +1.01 | -0.35 | - |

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
* Risk-free rate: Ken French `RF` (1-month T-bill, monthly), mean
  1.52% p.a. over the window
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
