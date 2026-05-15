# Low Volatility 252 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** default `TransactionCostConfig` (10 bps round-trip, 50 bps annual short borrow)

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
| Total return          | -75.48% |
| Annualised return     | -12.09% |
| Annualised volatility | 29.82% |
| Sharpe ratio          | -0.37 |
| Sortino ratio         | -0.56 |
| Max drawdown          | -87.20% |
| Calmar ratio          | -0.14 |
| Total costs (USD)     | 26,953.92 |
| Avg annual turnover   | 806.18% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0000 | 0.0142 |   0.0410 | 232.0000 |
|   2015 |  0.0001 | 0.0134 |   0.1179 | 252.0000 |
|   2016 | -0.0003 | 0.0195 |  -0.2166 | 252.0000 |
|   2017 | -0.0010 | 0.0113 |  -1.3567 | 251.0000 |
|   2018 | -0.0001 | 0.0157 |  -0.1298 | 251.0000 |
|   2019 | -0.0010 | 0.0156 |  -0.9922 | 252.0000 |
|   2020 | -0.0024 | 0.0247 |  -1.5391 | 253.0000 |
|   2021 |  0.0001 | 0.0215 |   0.0770 | 252.0000 |
|   2022 |  0.0018 | 0.0295 |   0.9508 | 251.0000 |
|   2023 | -0.0011 | 0.0178 |  -0.9823 | 250.0000 |
|   2024 |  0.0002 | 0.0155 |   0.1840 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **619 / 1077 / 619 / 1056**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 989
* 2020-02-28: 976
* 2020-03-31: 928
* 2020-04-30: 968
* 2020-05-29: 985
* 2020-06-30: 1001

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## Market-model regression vs SPY

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Strategy market beta (vs SPY)        | -0.802 |
| Strategy alpha (monthly, vs SPY)     | -0.0021 |
| Alpha SE (monthly)                   | 0.0063 |
| Alpha t-stat                         | -0.34 |
| Alpha 95% CI (monthly)               | [-0.0144, +0.0102] |
| Alpha 95% CI (annualised, x12)       | [-17.27%, +12.20%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | -75.48% | +194.60% | +288.81% |
| Annualised return | -12.09% | +10.42% | +13.16% |
| Annualised vol | 29.82% | 15.93% | - |
| Sharpe ratio | -0.37 | 0.55 | - |
| Sortino ratio | -0.56 | 0.61 | - |
| Max drawdown | -87.20% | -40.85% | - |
| Calmar ratio | -0.14 | 0.25 | - |
| Avg annual turnover | 806.18% | 265.20% | - |
| Total costs (USD) | 26,954 | 20,241 | - |
| Market beta vs SPY | -0.802 | +0.823 | - |
| Monthly alpha vs SPY | -0.0021 | -0.0004 | - |
| Alpha t-stat | -0.34 | -0.20 | - |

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
* Risk-free rate: flat 2.50% (FRED not configured
  in this run)
* SPY benchmark: EODHD `/eod` for SPY; loaded as a non-universe security

## What is intentionally not in this report

* No model fitting -- Momentum 12-1 is a closed-form formula.
* No walk-forward; this is a single backtest. WF runner exists
  (`equity_research.validation.walk_forward`) but is out of scope here.
* No multi-factor combinations; single-factor study only.
