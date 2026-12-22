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
| Total return          | +203.82% |
| Annualised return     | +10.73% |
| Annualised volatility | 14.85% |
| Sharpe ratio          | 0.66 |
| Sortino ratio         | 0.73 |
| Max drawdown          | -39.87% |
| Calmar ratio          | 0.27 |
| Total costs (USD)     | 12,260.44 |
| Avg annual turnover   | 264.84% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 |  0.0008 | 0.0055 |   2.2498 | 232.0000 |
|   2015 |  0.0003 | 0.0081 |   0.5733 | 252.0000 |
|   2016 |  0.0006 | 0.0071 |   1.3606 | 252.0000 |
|   2017 |  0.0006 | 0.0038 |   2.3950 | 251.0000 |
|   2018 | -0.0000 | 0.0076 |  -0.0191 | 251.0000 |
|   2019 |  0.0010 | 0.0058 |   2.8005 | 252.0000 |
|   2020 |  0.0005 | 0.0213 |   0.3800 | 253.0000 |
|   2021 |  0.0009 | 0.0069 |   2.0289 | 252.0000 |
|   2022 | -0.0003 | 0.0110 |  -0.3942 | 251.0000 |
|   2023 |  0.0000 | 0.0071 |   0.0556 | 250.0000 |
|   2024 |  0.0005 | 0.0058 |   1.4884 | 252.0000 |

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
| Strategy alpha (monthly, vs SPY)     | +0.0005 |
| Alpha SE (monthly)                   | 0.0019 |
| Alpha t-stat                         | +0.25 |
| Alpha 95% CI (monthly)               | [-0.0032, +0.0042] |
| Alpha 95% CI (annualised, x12)       | [-3.89%, +5.04%] |

**Statistical-significance read:** a t-stat with absolute value above 2 is the conventional bar for "alpha is distinguishable from zero on this sample". The 95% CI for the annualised alpha shows the practical-significance range — a CI spanning zero means the realised alpha is indistinguishable from noise.

Factor-loading vs the canonical low-vol benchmark (USMV) is deferred to the combined-portfolio report, where the factor-ETF correlations are computed alongside the momentum + low-vol blend.

## Cost sensitivity

_(no data)_

## vs Long-short top/bottom decile variant

| Metric | This (Long-only top decile) | Peer (Long-short top/bottom decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +203.82% | -69.44% | +288.81% |
| Annualised return | +10.73% | -10.30% | +13.16% |
| Annualised vol | 14.85% | 28.06% | - |
| Sharpe ratio | 0.66 | -0.30 | - |
| Sortino ratio | 0.73 | -0.47 | - |
| Max drawdown | -39.87% | -84.56% | - |
| Calmar ratio | 0.27 | -0.12 | - |
| Avg annual turnover | 264.84% | 774.39% | - |
| Total costs (USD) | 12,260 | 20,191 | - |
| Market beta vs SPY | +0.747 | -0.850 | - |
| Monthly alpha vs SPY | +0.0005 | +0.0010 | - |
| Alpha t-stat | +0.25 | +0.18 | - |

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
