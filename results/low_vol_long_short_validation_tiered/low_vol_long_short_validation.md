# Low Volatility 252 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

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
| Total return          | -61.40% |
| Annualised return     | -8.36% |
| Annualised volatility | 28.00% |
| Sharpe ratio          | -0.23 |
| Sortino ratio         | -0.35 |
| Max drawdown          | -80.84% |
| Calmar ratio          | -0.10 |
| Total costs (USD)     | 22,192.81 |
| Avg annual turnover   | 743.42% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0001 | 0.0113 |   0.1186 | 232.0000 |
|   2015 |  0.0003 | 0.0115 |   0.4413 | 252.0000 |
|   2016 | -0.0004 | 0.0168 |  -0.4092 | 252.0000 |
|   2017 | -0.0006 | 0.0091 |  -1.0764 | 251.0000 |
|   2018 |  0.0002 | 0.0136 |   0.1796 | 251.0000 |
|   2019 | -0.0007 | 0.0133 |  -0.8115 | 252.0000 |
|   2020 | -0.0023 | 0.0232 |  -1.5893 | 253.0000 |
|   2021 |  0.0004 | 0.0200 |   0.3393 | 252.0000 |
|   2022 |  0.0023 | 0.0308 |   1.1904 | 251.0000 |
|   2023 | -0.0015 | 0.0181 |  -1.3073 | 250.0000 |
|   2024 |  0.0002 | 0.0143 |   0.1940 | 252.0000 |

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
| Strategy market beta (vs SPY)        | -0.826 |
| Strategy alpha (monthly, vs SPY)     | +0.0024 |
| Alpha SE (monthly)                   | 0.0055 |
| Alpha t-stat                         | +0.44 |
| Alpha 95% CI (monthly)               | [-0.0083, +0.0132] |
| Alpha 95% CI (annualised, x12)       | [-10.02%, +15.84%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | -61.40% | +189.19% | +288.81% |
| Annualised return | -8.36% | +10.23% | +13.16% |
| Annualised vol | 28.00% | 14.27% | - |
| Sharpe ratio | -0.23 | 0.65 | - |
| Sortino ratio | -0.35 | 0.72 | - |
| Max drawdown | -80.84% | -39.07% | - |
| Calmar ratio | -0.10 | 0.26 | - |
| Avg annual turnover | 743.42% | 275.14% | - |
| Total costs (USD) | 22,193 | 12,634 | - |
| Market beta vs SPY | -0.826 | +0.710 | - |
| Monthly alpha vs SPY | +0.0024 | +0.0004 | - |
| Alpha t-stat | +0.44 | +0.22 | - |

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
