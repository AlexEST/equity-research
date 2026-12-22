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
| Total return          | +26.03% |
| Annualised return     | +2.14% |
| Annualised volatility | 24.94% |
| Sharpe ratio          | 0.15 |
| Sortino ratio         | 0.20 |
| Max drawdown          | -39.28% |
| Calmar ratio          | 0.05 |
| Total costs (USD)     | 39,155.00 |
| Avg annual turnover   | 1660.65% |

## Cumulative return vs SPY

![Equity vs SPY](equity_vs_spy.png)

SPY total return over the window: **+288.81%**.

## Drawdown

![Drawdown](drawdown.png)

## Yearly Sharpe

|   year |    mean |    std |   sharpe |    n_obs |
|-------:|--------:|-------:|---------:|---------:|
|   2014 | -0.0003 | 0.0098 |  -0.5297 | 232.0000 |
|   2015 |  0.0007 | 0.0119 |   0.9897 | 252.0000 |
|   2016 | -0.0012 | 0.0116 |  -1.6818 | 252.0000 |
|   2017 |  0.0004 | 0.0091 |   0.6980 | 251.0000 |
|   2018 |  0.0006 | 0.0118 |   0.8200 | 251.0000 |
|   2019 | -0.0006 | 0.0107 |  -0.9575 | 252.0000 |
|   2020 |  0.0020 | 0.0262 |   1.2171 | 253.0000 |
|   2021 | -0.0002 | 0.0196 |  -0.1795 | 252.0000 |
|   2022 |  0.0011 | 0.0211 |   0.8324 | 251.0000 |
|   2023 | -0.0007 | 0.0142 |  -0.7822 | 250.0000 |
|   2024 |  0.0005 | 0.0164 |   0.4833 | 252.0000 |

## Universe size over time

![Universe size](universe_size.png)

Min / max / first / last membership over the window: **200 / 215 / 200 / 211**.

COVID window (Jan -> Jun 2020):

* 2020-01-31: 210
* 2020-02-28: 208
* 2020-03-31: 208
* 2020-04-30: 208
* 2020-05-29: 209
* 2020-06-30: 210

Top-1000-by-mcap universes are dominated by names whose market cap stays comfortably above the $1B floor through the COVID drawdown, so the dip magnitude is small even with the mcap filter live. The 10% buffer band also keeps marginal members in across the trough rather than letting them churn out and back in.

Raw counts also exported to `universe_sizes.csv` alongside this report.

## French UMD correlation

UMD monthly series window in cache: 1927-01-31 -> 2026-03-31.

Aligned months in this run: **132**.

| Measure | Value |
| --- | --- |
| Raw Pearson(strategy, UMD)              | +0.776 |
| Residual Pearson(strategy - beta*MKT, UMD) | +0.730 |
| Strategy market beta (vs SPY)           | -0.181 |
| Strategy alpha (monthly, vs SPY)        | +0.0039 |
| Alpha SE (monthly)                      | 0.0049 |
| Alpha t-stat                            | +0.80 |
| Alpha 95% CI (annualised)               | [-6.89%, +16.31%] |

This variant is market-neutral by construction (gross 200%, net 0%), so the **raw** correlation against UMD is the apples-to-apples factor-purity read. The residual row is shown for cross-reference; the regression beta is small (by construction) and the residual correlation should track the raw correlation closely.

## Cost sensitivity

_(no data)_

## vs Long-only top decile variant

| Metric | This (Long-short top/bottom decile) | Peer (Long-only top decile) | SPY |
| --- | ---: | ---: | ---: |
| Total return | +26.03% | +324.04% | +288.81% |
| Annualised return | +2.14% | +14.17% | +13.16% |
| Annualised vol | 24.94% | 24.88% | - |
| Sharpe ratio | 0.15 | 0.60 | - |
| Sortino ratio | 0.20 | 0.76 | - |
| Max drawdown | -39.28% | -34.33% | - |
| Calmar ratio | 0.05 | 0.41 | - |
| Avg annual turnover | 1660.65% | 778.15% | - |
| Total costs (USD) | 39,155 | 29,130 | - |
| UMD raw correlation | +0.776 | -0.022 | - |
| UMD residual correlation | +0.730 | +0.429 | - |
| Market beta vs SPY | -0.181 | +1.039 | - |
| Monthly alpha vs SPY | +0.0039 | +0.0010 | - |
| Alpha t-stat | +0.80 | +0.31 | - |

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
