# Low Volatility 252 Long-short top/bottom decile validation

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
| Total return          | -51.16% |
| Annualised return     | -6.36% |
| Annualised volatility | 27.64% |
| Sharpe ratio          | -0.16 |
| Sortino ratio         | -0.23 |
| Max drawdown          | -76.46% |
| Calmar ratio          | -0.08 |
| Total costs (USD)     | 17,688.41 |
| Avg annual turnover   | 738.86% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0000 | 0.0109 |   0.0110 | 232.0000 |
|   2015 |  0.0004 | 0.0114 |   0.5948 | 252.0000 |
|   2016 | -0.0004 | 0.0167 |  -0.4197 | 252.0000 |
|   2017 | -0.0006 | 0.0089 |  -0.9970 | 251.0000 |
|   2018 |  0.0003 | 0.0129 |   0.3825 | 251.0000 |
|   2019 | -0.0004 | 0.0130 |  -0.5406 | 252.0000 |
|   2020 | -0.0020 | 0.0238 |  -1.3561 | 253.0000 |
|   2021 |  0.0004 | 0.0194 |   0.3074 | 252.0000 |
|   2022 |  0.0027 | 0.0296 |   1.4333 | 251.0000 |
|   2023 | -0.0017 | 0.0185 |  -1.4461 | 250.0000 |
|   2024 |  0.0002 | 0.0145 |   0.1968 | 252.0000 |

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

## Market-model regression vs SPY

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Strategy market beta (vs SPY)        | -0.895 |
| Strategy alpha (monthly, vs SPY)     | +0.0049 |
| Alpha SE (monthly)                   | 0.0054 |
| Alpha t-stat                         | +0.91 |
| Alpha 95% CI (monthly)               | [-0.0056, +0.0155] |
| Alpha 95% CI (annualised, x12)       | [-6.77%, +18.59%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | -50.10%        | -6.18%              |    -0.15 | -76.24%        |        16,286 |
|               10 | -51.16%        | -6.36%              |    -0.16 | -76.46%        |        17,688 |
|               20 | -53.21%        | -6.73%              |    -0.17 | -76.90%        |        20,418 |
|               30 | -55.18%        | -7.10%              |    -0.18 | -77.33%        |        23,050 |

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | -51.16% | +194.73% | +288.81% |
| Annualised return | -6.36% | +10.42% | +13.16% |
| Annualised vol | 27.64% | 14.32% | - |
| Sharpe ratio | -0.16 | 0.66 | - |
| Sortino ratio | -0.23 | 0.73 | - |
| Max drawdown | -76.46% | -39.30% | - |
| Calmar ratio | -0.08 | 0.27 | - |
| Avg annual turnover | 738.86% | 273.47% | - |
| Total costs (USD) | 17,688 | 7,156 | - |
| Market beta vs SPY | -0.895 | +0.709 | - |
| Monthly alpha vs SPY | +0.0049 | +0.0006 | - |
| Alpha t-stat | +0.91 | +0.30 | - |

See `../low_vol_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `low_vol_long_short_validation.md` -- this report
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
