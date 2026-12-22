# Low Volatility 252 Long-only top decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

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
| Total return          | +193.60% |
| Annualised return     | +10.38% |
| Annualised volatility | 14.32% |
| Sharpe ratio          | 0.65 |
| Sortino ratio         | 0.73 |
| Max drawdown          | -39.30% |
| Calmar ratio          | 0.26 |
| Total costs (USD)     | 7,750.44 |
| Avg annual turnover   | 273.47% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0007 | 0.0054 |   2.1616 | 232.0000 |
|   2015 |  0.0003 | 0.0080 |   0.6177 | 252.0000 |
|   2016 |  0.0005 | 0.0070 |   1.2145 | 252.0000 |
|   2017 |  0.0006 | 0.0037 |   2.5452 | 251.0000 |
|   2018 |  0.0000 | 0.0075 |   0.1026 | 251.0000 |
|   2019 |  0.0010 | 0.0055 |   2.8419 | 252.0000 |
|   2020 |  0.0004 | 0.0206 |   0.2740 | 253.0000 |
|   2021 |  0.0008 | 0.0065 |   1.9687 | 252.0000 |
|   2022 | -0.0002 | 0.0105 |  -0.2525 | 251.0000 |
|   2023 |  0.0000 | 0.0067 |   0.0014 | 250.0000 |
|   2024 |  0.0006 | 0.0054 |   1.7092 | 252.0000 |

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
| Strategy market beta (vs SPY)        | +0.710 |
| Strategy alpha (monthly, vs SPY)     | +0.0005 |
| Alpha SE (monthly)                   | 0.0018 |
| Alpha t-stat                         | +0.29 |
| Alpha 95% CI (monthly)               | [-0.0031, +0.0041] |
| Alpha 95% CI (annualised, x12)       | [-3.69%, +4.96%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +193.60% | -52.45% | +288.81% |
| Annualised return | +10.38% | -6.59% | +13.16% |
| Annualised vol | 14.32% | 27.64% | - |
| Sharpe ratio | 0.65 | -0.16 | - |
| Sortino ratio | 0.73 | -0.25 | - |
| Max drawdown | -39.30% | -76.77% | - |
| Calmar ratio | 0.26 | -0.09 | - |
| Avg annual turnover | 273.47% | 738.86% | - |
| Total costs (USD) | 7,750 | 19,536 | - |
| Market beta vs SPY | +0.710 | -0.895 | - |
| Monthly alpha vs SPY | +0.0005 | +0.0047 | - |
| Alpha t-stat | +0.29 | +0.88 | - |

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
