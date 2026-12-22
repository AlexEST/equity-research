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
| Total return          | +43.50% |
| Annualised return     | +3.37% |
| Annualised volatility | 26.61% |
| Sharpe ratio          | 0.20 |
| Sortino ratio         | 0.25 |
| Max drawdown          | -38.34% |
| Calmar ratio          | 0.09 |
| Total costs (USD)     | 27,080.14 |
| Avg annual turnover   | 1574.16% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0007 | 0.0096 |  -1.1038 | 232.0000 |
|   2015 |  0.0008 | 0.0133 |   0.8966 | 252.0000 |
|   2016 | -0.0012 | 0.0136 |  -1.3484 | 252.0000 |
|   2017 |  0.0004 | 0.0101 |   0.6044 | 251.0000 |
|   2018 |  0.0005 | 0.0101 |   0.8160 | 251.0000 |
|   2019 | -0.0001 | 0.0121 |  -0.1544 | 252.0000 |
|   2020 |  0.0012 | 0.0330 |   0.5744 | 253.0000 |
|   2021 |  0.0004 | 0.0188 |   0.3394 | 252.0000 |
|   2022 |  0.0014 | 0.0224 |   0.9906 | 251.0000 |
|   2023 | -0.0005 | 0.0135 |  -0.5585 | 250.0000 |
|   2024 |  0.0007 | 0.0119 |   0.9285 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **616 / 1076 / 616 / 1054**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 985
* 2020-02-28: 974
* 2020-03-31: 921
* 2020-04-30: 961
* 2020-05-29: 985
* 2020-06-30: 1000

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.887 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.819 |
| Strategy market beta (vs SPY)           | -0.312 |
| Strategy alpha (monthly, vs SPY)        | +0.0061 |
| Alpha SE (monthly)                      | 0.0047 |
| Alpha t-stat                            | +1.31 |
| Alpha 95% CI (annualised)               | [-3.68%, +18.34%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +50.11%        | +3.80%              |     0.22 | -38.32%        |        23,057 |
|               10 | +43.50%        | +3.37%              |     0.2  | -38.34%        |        27,080 |
|               20 | +31.12%        | +2.52%              |     0.17 | -38.46%        |        34,542 |
|               30 | +19.77%        | +1.67%              |     0.14 | -40.80%        |        41,283 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +43.50% | +389.83% | +288.81% |
| Annualised return | +3.37% | +15.69% | +13.16% |
| Annualised vol | 26.61% | 25.72% | - |
| Sharpe ratio | 0.20 | 0.64 | - |
| Sortino ratio | 0.25 | 0.82 | - |
| Max drawdown | -38.34% | -39.91% | - |
| Calmar ratio | 0.09 | 0.39 | - |
| Avg annual turnover | 1574.16% | 745.25% | - |
| Total costs (USD) | 27,080 | 15,168 | - |
| UMD raw correlation | +0.887 | -0.101 | - |
| UMD residual correlation | +0.819 | +0.327 | - |
| Market beta vs SPY | -0.312 | +1.203 | - |
| Monthly alpha vs SPY | +0.0061 | +0.0009 | - |
| Alpha t-stat | +1.31 | +0.26 | - |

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
