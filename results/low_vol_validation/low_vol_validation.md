# Low Volatility 252 Long-only top decile validation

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
| Total return          | +212.60% |
| Annualised return     | +11.02% |
| Annualised volatility | 14.84% |
| Sharpe ratio          | 0.68 |
| Sortino ratio         | 0.75 |
| Max drawdown          | -39.86% |
| Calmar ratio          | 0.28 |
| Total costs (USD)     | 6,842.79 |
| Avg annual turnover   | 264.84% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0008 | 0.0055 |   2.2956 | 232.0000 |
|   2015 |  0.0003 | 0.0081 |   0.5941 | 252.0000 |
|   2016 |  0.0006 | 0.0071 |   1.3819 | 252.0000 |
|   2017 |  0.0006 | 0.0038 |   2.4339 | 251.0000 |
|   2018 | -0.0000 | 0.0076 |  -0.0006 | 251.0000 |
|   2019 |  0.0010 | 0.0058 |   2.8192 | 252.0000 |
|   2020 |  0.0005 | 0.0213 |   0.3895 | 253.0000 |
|   2021 |  0.0009 | 0.0069 |   2.0578 | 252.0000 |
|   2022 | -0.0003 | 0.0110 |  -0.3799 | 251.0000 |
|   2023 |  0.0000 | 0.0071 |   0.0768 | 250.0000 |
|   2024 |  0.0006 | 0.0058 |   1.5143 | 252.0000 |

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

## Market-model regression vs SPY

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Strategy market beta (vs SPY)        | +0.747 |
| Strategy alpha (monthly, vs SPY)     | +0.0007 |
| Alpha SE (monthly)                   | 0.0019 |
| Alpha t-stat                         | +0.37 |
| Alpha 95% CI (monthly)               | [-0.0030, +0.0044] |
| Alpha 95% CI (annualised, x12)       | [-3.62%, +5.30%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +214.88%       | +11.09%             |     0.68 | -39.86%        |         5,429 |
|               10 | +212.60%       | +11.02%             |     0.68 | -39.86%        |         6,843 |
|               20 | +208.08%       | +10.87%             |     0.67 | -39.87%        |         9,633 |
|               30 | +203.62%       | +10.72%             |     0.66 | -39.87%        |        12,376 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +212.60% | -66.57% | +288.81% |
| Annualised return | +11.02% | -9.56% | +13.16% |
| Annualised vol | 14.84% | 28.06% | - |
| Sharpe ratio | 0.68 | -0.27 | - |
| Sortino ratio | 0.75 | -0.43 | - |
| Max drawdown | -39.86% | -83.91% | - |
| Calmar ratio | 0.28 | -0.11 | - |
| Avg annual turnover | 264.84% | 774.39% | - |
| Total costs (USD) | 6,843 | 15,397 | - |
| Market beta vs SPY | +0.747 | -0.851 | - |
| Monthly alpha vs SPY | +0.0007 | +0.0017 | - |
| Alpha t-stat | +0.37 | +0.30 | - |

See `../low_vol_strategy_summary.md` for the cross-variant decomposition (how much of long-only outperformance came from market beta vs alpha) and the multi-strategy fit discussion.

## Files

* `low_vol_validation.md` -- this report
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
