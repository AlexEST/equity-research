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
| Total return          | +197.82% |
| Annualised return     | +10.53% |
| Annualised volatility | 14.26% |
| Sharpe ratio          | 0.67 |
| Sortino ratio         | 0.74 |
| Max drawdown          | -39.05% |
| Calmar ratio          | 0.27 |
| Total costs (USD)     | 7,215.86 |
| Avg annual turnover   | 275.14% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0007 | 0.0054 |   2.1305 | 232.0000 |
|   2015 |  0.0003 | 0.0080 |   0.6568 | 252.0000 |
|   2016 |  0.0005 | 0.0070 |   1.2354 | 252.0000 |
|   2017 |  0.0006 | 0.0037 |   2.5790 | 251.0000 |
|   2018 |  0.0000 | 0.0075 |   0.0636 | 251.0000 |
|   2019 |  0.0010 | 0.0055 |   2.8323 | 252.0000 |
|   2020 |  0.0004 | 0.0204 |   0.2957 | 253.0000 |
|   2021 |  0.0008 | 0.0064 |   1.9445 | 252.0000 |
|   2022 | -0.0001 | 0.0105 |  -0.2146 | 251.0000 |
|   2023 |  0.0000 | 0.0066 |   0.0495 | 250.0000 |
|   2024 |  0.0006 | 0.0054 |   1.6850 | 252.0000 |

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

## Market-model regression vs SPY

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Strategy market beta (vs SPY)        | +0.709 |
| Strategy alpha (monthly, vs SPY)     | +0.0006 |
| Alpha SE (monthly)                   | 0.0018 |
| Alpha t-stat                         | +0.35 |
| Alpha 95% CI (monthly)               | [-0.0029, +0.0042] |
| Alpha 95% CI (annualised, x12)       | [-3.53%, +5.06%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

|   bps_round_trip | total_return   | annualized_return   |   sharpe | max_drawdown   |   total_costs |
|-----------------:|:---------------|:--------------------|---------:|:---------------|--------------:|
|                5 | +200.08%       | +10.60%             |     0.67 | -39.05%        |         5,790 |
|               10 | +197.82%       | +10.53%             |     0.67 | -39.05%        |         7,216 |
|               20 | +193.34%       | +10.37%             |     0.66 | -39.06%        |        10,031 |
|               30 | +188.93%       | +10.22%             |     0.65 | -39.07%        |        12,796 |

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +197.82% | -57.96% | +288.81% |
| Annualised return | +10.53% | -7.64% | +13.16% |
| Annualised vol | 14.26% | 28.00% | - |
| Sharpe ratio | 0.67 | -0.20 | - |
| Sortino ratio | 0.74 | -0.30 | - |
| Max drawdown | -39.05% | -80.12% | - |
| Calmar ratio | 0.27 | -0.10 | - |
| Avg annual turnover | 275.14% | 743.42% | - |
| Total costs (USD) | 7,216 | 17,180 | - |
| Market beta vs SPY | +0.709 | -0.827 | - |
| Monthly alpha vs SPY | +0.0006 | +0.0031 | - |
| Alpha t-stat | +0.35 | +0.56 | - |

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
