# Momentum 12-1 Long-short top/bottom decile validation

**Window:** 2014-01-01 -> 2024-12-31
**Initial capital:** 100,000
**Rebalance:** monthly
**Universe rule:** custom (see below)
**Costs:** mcap-tiered `MCapTieredCostConfig` (6 / 10 / 20 / 30 bps round-trip by mcap tier, 50 bps annual short borrow)

Gross exposure: 200%, net exposure: +0%.

> Universe: top-200 by market cap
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
| Total return          | +7.10% |
| Annualised return     | +0.63% |
| Annualised volatility | 24.67% |
| Sharpe ratio          | 0.09 |
| Sortino ratio         | 0.11 |
| Max drawdown          | -41.00% |
| Calmar ratio          | 0.02 |
| Total costs (USD)     | 16,569.77 |
| Avg annual turnover   | 1657.21% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0003 | 0.0094 |  -0.4747 | 232.0000 |
|   2015 |  0.0007 | 0.0117 |   0.9555 | 252.0000 |
|   2016 | -0.0013 | 0.0118 |  -1.7765 | 252.0000 |
|   2017 |  0.0003 | 0.0086 |   0.4910 | 251.0000 |
|   2018 |  0.0005 | 0.0116 |   0.7220 | 251.0000 |
|   2019 | -0.0006 | 0.0108 |  -0.8685 | 252.0000 |
|   2020 |  0.0012 | 0.0270 |   0.7177 | 253.0000 |
|   2021 | -0.0004 | 0.0178 |  -0.3553 | 252.0000 |
|   2022 |  0.0011 | 0.0203 |   0.8581 | 251.0000 |
|   2023 | -0.0007 | 0.0151 |  -0.6862 | 250.0000 |
|   2024 |  0.0010 | 0.0164 |   0.9742 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **200 / 215 / 200 / 208**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 210
* 2020-02-28: 208
* 2020-03-31: 205
* 2020-04-30: 205
* 2020-05-29: 205
* 2020-06-30: 209

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.830 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.770 |
| Strategy market beta (vs SPY)           | -0.266 |
| Strategy alpha (monthly, vs SPY)        | +0.0035 |
| Alpha SE (monthly)                      | 0.0049 |
| Alpha t-stat                            | +0.73 |
| Alpha 95% CI (annualised)               | [-7.22%, +15.73%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +7.10% | +279.69% | +288.81% |
| Annualised return | +0.63% | +13.01% | +13.16% |
| Annualised vol | 24.67% | 24.22% | - |
| Sharpe ratio | 0.09 | 0.56 | - |
| Sortino ratio | 0.11 | 0.71 | - |
| Max drawdown | -41.00% | -36.38% | - |
| Calmar ratio | 0.02 | 0.36 | - |
| Avg annual turnover | 1657.21% | 783.24% | - |
| Total costs (USD) | 16,570 | 7,793 | - |
| UMD raw correlation | +0.830 | +0.016 | - |
| UMD residual correlation | +0.770 | +0.538 | - |
| Market beta vs SPY | -0.266 | +1.014 | - |
| Monthly alpha vs SPY | +0.0035 | +0.0002 | - |
| Alpha t-stat | +0.73 | +0.07 | - |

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
