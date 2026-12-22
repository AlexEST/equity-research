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
| Total return          | +32.20% |
| Annualised return     | +2.59% |
| Annualised volatility | 26.59% |
| Sharpe ratio          | 0.17 |
| Sortino ratio         | 0.21 |
| Max drawdown          | -40.00% |
| Calmar ratio          | 0.06 |
| Total costs (USD)     | 27,742.66 |
| Avg annual turnover   | 1579.58% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0005 | 0.0084 |  -0.9083 | 232.0000 |
|   2015 |  0.0009 | 0.0129 |   1.1115 | 252.0000 |
|   2016 | -0.0012 | 0.0136 |  -1.3775 | 252.0000 |
|   2017 |  0.0002 | 0.0093 |   0.4058 | 251.0000 |
|   2018 |  0.0001 | 0.0094 |   0.2416 | 251.0000 |
|   2019 | -0.0001 | 0.0119 |  -0.1616 | 252.0000 |
|   2020 |  0.0014 | 0.0324 |   0.6914 | 253.0000 |
|   2021 | -0.0002 | 0.0197 |  -0.1391 | 252.0000 |
|   2022 |  0.0017 | 0.0234 |   1.1854 | 251.0000 |
|   2023 | -0.0008 | 0.0141 |  -0.8990 | 250.0000 |
|   2024 |  0.0009 | 0.0121 |   1.2026 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **876 / 1072 / 876 / 1048**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 1061
* 2020-02-28: 1059
* 2020-03-31: 1050
* 2020-04-30: 1054
* 2020-05-29: 1053
* 2020-06-30: 1061

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.888 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.820 |
| Strategy market beta (vs SPY)           | -0.327 |
| Strategy alpha (monthly, vs SPY)        | +0.0057 |
| Alpha SE (monthly)                      | 0.0048 |
| Alpha t-stat                            | +1.19 |
| Alpha 95% CI (annualised)               | [-4.42%, +18.15%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +38.35%        | +3.02%              |     0.19 | -38.81%        |        23,816 |
|               10 | +32.20%        | +2.59%              |     0.17 | -40.00%        |        27,743 |
|               20 | +20.69%        | +1.74%              |     0.14 | -42.31%        |        35,042 |
|               30 | +10.14%        | +0.89%              |     0.11 | -44.54%        |        41,658 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +32.20% | +301.46% | +288.81% |
| Annualised return | +2.59% | +13.59% | +13.16% |
| Annualised vol | 26.59% | 24.80% | - |
| Sharpe ratio | 0.17 | 0.58 | - |
| Sortino ratio | 0.21 | 0.74 | - |
| Max drawdown | -40.00% | -38.07% | - |
| Calmar ratio | 0.06 | 0.36 | - |
| Avg annual turnover | 1579.58% | 756.57% | - |
| Total costs (USD) | 27,743 | 14,279 | - |
| UMD raw correlation | +0.888 | -0.078 | - |
| UMD residual correlation | +0.820 | +0.367 | - |
| Market beta vs SPY | -0.327 | +1.165 | - |
| Monthly alpha vs SPY | +0.0057 | -0.0004 | - |
| Alpha t-stat | +1.19 | -0.12 | - |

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
